"""Krok „Sprawdź w innych źródłach”: repozytorium DSpace uczelni.

Praca z DOI jest szukana w repozytorium DSpace bieżącej uczelni (publiczne
API, wysyłany jest tylko DOI). Pewny odpowiednik (jeden rekord z tym samym
DOI) pokazuje się w panelu źródeł i po utworzeniu rekordu w BPP zapisuje się
jako ``Odpowiednik_DSpace`` — link „Repozytorium DSpace” jest od razu na
stronie pracy. Wszystko bez sieci: klient repozytorium jest podstawiany.
"""

from unittest.mock import MagicMock, patch

import pytest
import requests
from django.contrib.contenttypes.models import ContentType
from django.template.loader import render_to_string

from dspace_api.models import SPOSOB_DOPASOWANIA, Odpowiednik_DSpace
from dspace_api.wyszukiwanie import RekordDSpace
from importer_publikacji.models import ImportSession
from importer_publikacji.views.publikacja import _create_publication, _resolve_jezyk
from importer_publikacji.zrodla import (
    KLUCZ_DSPACE,
    KLUCZ_ZRODEL,
    STAN_NIE_SPRAWDZONO,
    STAN_NIEJEDNOZNACZNE,
    STAN_ZNALEZIONO,
    ZRODLO_DSPACE,
)

from .test_fd512_laczenie_zrodel import DOI, _pobierz, _sesja, _z_crossref

API = "https://repozytorium.example.edu.pl/server/api"
UUID = "0f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0"


def _rekord(uuid=UUID, doi=DOI):
    return RekordDSpace(
        uuid=uuid,
        handle="11315/123",
        url=f"https://repozytorium.example.edu.pl/items/{uuid}",
        tytul="Łączenie źródeł w praktyce",
        rok="2024",
        doi={doi},
    )


def _klient(wynik):
    klient = MagicMock()
    if isinstance(wynik, Exception):
        klient.szukaj_po_doi.side_effect = wynik
    else:
        klient.szukaj_po_doi.return_value = wynik
    return klient


def _wpisy_dspace(sesja):
    return [
        w for w in sesja.normalized_data[KLUCZ_ZRODEL] if w["zrodlo"] == ZRODLO_DSPACE
    ]


@pytest.fixture
def uczelnia_z_dspace(uczelnia):
    uczelnia.dspace_api_endpoint = API
    uczelnia.save()
    return uczelnia


@pytest.mark.django_db
def test_pewny_odpowiednik_zapisany_po_utworzeniu_rekordu(
    importer_user,
    uczelnia_z_dspace,
    charaktery_formalne,
    jezyki,
    statusy_korekt,
    typy_kbn,
    zrodlo,
):
    from bpp.models import Charakter_Formalny, Typ_KBN

    klient = _klient([_rekord(), _rekord(uuid="inny", doi="10.1/inny")])
    sesja = _sesja(importer_user, uczelnia=uczelnia_z_dspace)
    with patch(
        "importer_publikacji.zrodla._klient_dspace", return_value=klient
    ) as fabryka:
        sesja = _pobierz(sesja, _z_crossref())

    fabryka.assert_called_once_with(API, "")
    # Do repozytorium idzie wyłącznie DOI.
    klient.szukaj_po_doi.assert_called_once_with(DOI)
    (wpis,) = _wpisy_dspace(sesja)
    assert wpis["stan"] == STAN_ZNALEZIONO
    assert wpis["url"].endswith(UUID)
    assert sesja.matched_data[KLUCZ_DSPACE]["handle"] == "11315/123"
    panel = render_to_string(
        "importer_publikacji/partials/_zrodla_danych.html", {"session": sesja}
    )
    assert "praca jest w repozytorium uczelni" in panel
    assert f'href="{wpis["url"]}"' in panel

    sesja.normalized_data["year"] = 2024
    sesja.jezyk = _resolve_jezyk("pl")
    sesja.charakter_formalny = Charakter_Formalny.objects.first()
    sesja.typ_kbn = Typ_KBN.objects.first()
    sesja.zrodlo = zrodlo
    sesja.save()
    rekord = _create_publication(sesja)

    odpowiednik = Odpowiednik_DSpace.objects.get(
        content_type=ContentType.objects.get_for_model(rekord),
        object_id=rekord.pk,
        uczelnia=uczelnia_z_dspace,
    )
    assert odpowiednik.handle == "11315/123"
    assert str(odpowiednik.dspace_uuid) == UUID
    assert odpowiednik.sposob == SPOSOB_DOPASOWANIA.DOI


@pytest.mark.django_db
def test_bez_adresu_dspace_zrodlo_pominiete(importer_user, uczelnia):
    uczelnia.dspace_api_endpoint = ""
    uczelnia.save()
    sesja = _sesja(importer_user, uczelnia=uczelnia)
    with patch("importer_publikacji.zrodla._klient_dspace") as fabryka:
        sesja = _pobierz(sesja, _z_crossref())

    fabryka.assert_not_called()
    assert _wpisy_dspace(sesja) == []
    assert KLUCZ_DSPACE not in sesja.matched_data


@pytest.mark.django_db
def test_blad_sieci_dspace_nie_przerywa_importu(
    importer_user, uczelnia_z_dspace, caplog
):
    klient = _klient(requests.exceptions.ConnectTimeout("repozytorium milczy"))
    sesja = _sesja(importer_user, uczelnia=uczelnia_z_dspace)
    with patch("importer_publikacji.zrodla._klient_dspace", return_value=klient):
        sesja = _pobierz(sesja, _z_crossref())

    assert sesja.status == ImportSession.Status.FETCHED
    assert sesja.authors.count() == 2
    (wpis,) = _wpisy_dspace(sesja)
    assert wpis["stan"] == STAN_NIE_SPRAWDZONO
    assert KLUCZ_DSPACE not in sesja.matched_data
    assert any(
        r.levelname == "WARNING" and r.exc_info and "DSpace" in r.getMessage()
        for r in caplog.records
    )


@pytest.mark.django_db
def test_kilka_rekordow_z_tym_doi_nie_jest_pewne(importer_user, uczelnia_z_dspace):
    klient = _klient([_rekord(), _rekord(uuid="1f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0")])
    sesja = _sesja(importer_user, uczelnia=uczelnia_z_dspace)
    with patch("importer_publikacji.zrodla._klient_dspace", return_value=klient):
        sesja = _pobierz(sesja, _z_crossref())

    (wpis,) = _wpisy_dspace(sesja)
    assert wpis["stan"] == STAN_NIEJEDNOZNACZNE
    assert KLUCZ_DSPACE not in sesja.matched_data
