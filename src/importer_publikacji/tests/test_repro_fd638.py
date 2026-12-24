"""FD#638: pola CrossRef pokazywane jako „Ignorowane” — mapowanie i opis.

Klient (Akademia Pożarnicza) zgłosił, że importer pokazuje 17 pól CrossRef
jako „Ignorowane”, czyli tracone. Część z nich niesie dane, które BPP może
przyjąć: datę utworzenia rekordu (→ „Dostęp dnia”, płatny albo wolny zależnie
od licencji), DOI książki nadrzędnej (``relation.is-part-of``), daty wydania
(rok) i podtytuł. Reszta to metadane techniczne rejestru CrossRef — te
pokazujemy w osobnej grupie z wyjaśnieniem, dlaczego są pomijane.
"""

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.const import CHARAKTER_OGOLNY_ROZDZIAL
from bpp.models import Wydawnictwo_Zwarte
from importer_publikacji.crossref_fields import categorize_crossref_fields
from importer_publikacji.models import ImportSession
from importer_publikacji.providers.crossref import publikacja_z_danych_crossref
from importer_publikacji.views.publikacja import _create_publication, _resolve_jezyk

from .test_fd512_laczenie_zrodel import _sesja

CC_BY = "https://creativecommons.org/licenses/by/4.0/"
DOI_KSIAZKI = "10.70402/apoz.2026.wasb.9788398070447"

# Fragment odpowiedzi CrossRef ze zgłoszenia (rozdział z monografii AP).
DANE_ZE_ZGLOSZENIA = {
    "DOI": "10.70402/apoz.2026.wasb.9788398070447.01",
    "type": "book-chapter",
    "title": ["Rozdział"],
    "content-domain": {"crossmark-restriction": False, "domain": []},
    "created": {
        "date-parts": [[2026, 10, 1]],
        "date-time": "2026-10-01T14:28:03Z",
        "timestamp": 1790864883000,
    },
    "deposited": {"date-parts": [[2026, 10, 1]]},
    "indexed": {"date-parts": [[2026, 11, 16]], "version": "4.9.1"},
    "is-referenced-by-count": 0,
    "issued": {"date-parts": [[2026, 10]]},
    "member": "51177",
    "prefix": "10.70402",
    "published": {"date-parts": [[2026, 10]]},
    "published-online": {"date-parts": [[2026, 10]]},
    "reference-count": 0,
    "references-count": 0,
    "relation": {
        "is-part-of": [
            {
                "asserted-by": "object",
                "id": f"https://doi.org/{DOI_KSIAZKI}",
                "id-type": "doi",
            }
        ]
    },
    "score": 1,
    "short-title": [],
    "source": "Crossref",
    "subtitle": [],
}


def test_kategoryzacja_nie_pokazuje_pol_ze_zgloszenia_jako_ignorowanych():
    wynik = categorize_crossref_fields(DANE_ZE_ZGLOSZENIA)

    assert wynik["ignorowane"] == []

    wyodrebnione = {k for k, _v in wynik["wyodrebnione"]}
    assert {
        "created",
        "issued",
        "published",
        "published-online",
        "relation",
        "subtitle",
    } <= wyodrebnione

    pominiete = {k: powod for k, _v, powod in wynik["pominiete"]}
    assert set(pominiete) == {
        "content-domain",
        "deposited",
        "indexed",
        "is-referenced-by-count",
        "member",
        "prefix",
        "reference-count",
        "references-count",
        "score",
        "short-title",
        "source",
    }
    assert all(pominiete.values())


def test_kategoryzacja_obejmuje_wszystkie_klucze():
    dane = {**DANE_ZE_ZGLOSZENIA, "funder": [{"name": "NCN"}]}
    wynik = categorize_crossref_fields(dane)
    klucze = (
        [k for k, _v in wynik["wyodrebnione"]]
        + [k for k, _v, _p in wynik["pominiete"]]
        + [k for k, _v in wynik["ignorowane"]]
        + [k for k, _v in wynik["obce"]]
    )
    assert sorted(klucze) == sorted(dane)
    assert [k for k, _v in wynik["obce"]] == ["funder"]


def test_provider_czyta_date_utworzenia_i_doi_nadrzednego():
    publikacja = publikacja_z_danych_crossref(DANE_ZE_ZGLOSZENIA)
    assert publikacja.extra["dostep_dnia"] == "2026-10-01"
    assert publikacja.extra["doi_nadrzednego"] == DOI_KSIAZKI
    assert publikacja.year == 2026


def test_rok_z_issued_gdy_brak_published():
    dane = {**DANE_ZE_ZGLOSZENIA}
    del dane["published"]
    dane["issued"] = {"date-parts": [[2025, 3]]}
    assert publikacja_z_danych_crossref(dane).year == 2025


def test_rok_published_ma_pierwszenstwo():
    dane = {**DANE_ZE_ZGLOSZENIA, "issued": {"date-parts": [[2025]]}}
    assert publikacja_z_danych_crossref(dane).year == 2026


def test_niepelna_data_utworzenia_nie_daje_dostepu_dnia():
    dane = {**DANE_ZE_ZGLOSZENIA, "created": {"date-parts": [[2026, 10]]}}
    assert "dostep_dnia" not in publikacja_z_danych_crossref(dane).extra


def test_bez_relacji_brak_doi_nadrzednego():
    dane = {**DANE_ZE_ZGLOSZENIA}
    del dane["relation"]
    assert "doi_nadrzednego" not in publikacja_z_danych_crossref(dane).extra


def test_podtytul_dolaczony_do_tytulu():
    dane = {**DANE_ZE_ZGLOSZENIA, "title": ["Pożary"], "subtitle": ["studium"]}
    assert publikacja_z_danych_crossref(dane).title == "Pożary: studium"


def test_podtytul_juz_w_tytule_nie_jest_dublowany():
    dane = {
        **DANE_ZE_ZGLOSZENIA,
        "title": ["Pożary: studium"],
        "subtitle": ["studium"],
    }
    assert publikacja_z_danych_crossref(dane).title == "Pożary: studium"


@pytest.fixture
def utworz(
    importer_user,
    uczelnia,
    charaktery_formalne,
    jezyki,
    statusy_korekt,
    typy_kbn,
    zrodlo,
):
    def _utworz(**dane):
        from bpp.models import Charakter_Formalny, Typ_KBN

        sesja = _sesja(importer_user, uczelnia=uczelnia)
        sesja.normalized_data = {"title": "Praca", "year": 2026, **dane}
        sesja.jezyk = _resolve_jezyk("pl")
        sesja.charakter_formalny = Charakter_Formalny.objects.first()
        sesja.typ_kbn = Typ_KBN.objects.first()
        sesja.zrodlo = zrodlo
        sesja.save()
        rekord = _create_publication(sesja)
        rekord.refresh_from_db()
        return rekord

    return _utworz


@pytest.mark.django_db
def test_dostep_dnia_platny_bez_licencji_cc(utworz):
    rekord = utworz(dostep_dnia="2026-10-01")
    assert str(rekord.dostep_dnia) == "2026-10-01"
    assert rekord.public_dostep_dnia is None


@pytest.mark.django_db
def test_dostep_dnia_platny_przy_licencji_innej_niz_cc(utworz):
    rekord = utworz(
        dostep_dnia="2026-10-01",
        license_url="https://www.elsevier.com/tdm/userlicense/1.0/",
    )
    assert str(rekord.dostep_dnia) == "2026-10-01"
    assert rekord.public_dostep_dnia is None


@pytest.mark.django_db
def test_dostep_dnia_wolny_przy_licencji_cc(utworz):
    rekord = utworz(dostep_dnia="2026-10-01", license_url=CC_BY)
    assert str(rekord.public_dostep_dnia) == "2026-10-01"
    assert rekord.dostep_dnia is None


@pytest.mark.django_db
def test_bez_daty_pola_dostepu_puste(utworz):
    rekord = utworz(license_url=CC_BY)
    assert rekord.dostep_dnia is None
    assert rekord.public_dostep_dnia is None


@pytest.fixture
def sesja_rozdzialu(importer_user, charaktery_formalne, typy_kbn, jezyki):
    from bpp.models import Typ_KBN

    roz = charaktery_formalne["ROZ"]
    roz.charakter_ogolny = CHARAKTER_OGOLNY_ROZDZIAL
    roz.save()
    return ImportSession.objects.create(
        created_by=importer_user,
        provider_name="CrossRef",
        identifier=DANE_ZE_ZGLOSZENIA["DOI"],
        raw_data=DANE_ZE_ZGLOSZENIA,
        normalized_data={
            "doi": DANE_ZE_ZGLOSZENIA["DOI"],
            "title": "Rozdział",
            "doi_nadrzednego": DOI_KSIAZKI,
        },
        charakter_formalny=roz,
        rodzaj_rekordu=ImportSession.RodzajRekordu.ZWARTE,
        jest_wydawnictwem_zwartym=True,
        typ_kbn=Typ_KBN.objects.get(skrot="PO"),
        jezyk=jezyki["pol."],
        status=ImportSession.Status.VERIFIED,
    )


def _krok_zrodla(client, sesja):
    url = reverse("importer_publikacji:source", kwargs={"session_id": sesja.pk})
    response = client.get(url)
    assert response.status_code == 200
    return response


@pytest.mark.django_db
def test_wydawnictwo_nadrzedne_podpowiedziane_po_doi(importer_client, sesja_rozdzialu):
    ksiazka = baker.make(
        Wydawnictwo_Zwarte, tytul_oryginalny="Monografia AP", doi=DOI_KSIAZKI.upper()
    )
    response = _krok_zrodla(importer_client, sesja_rozdzialu)
    assert response.context["wydawnictwo_nadrzedne_obj"] == ksiazka
    assert response.context["form"].initial["wydawnictwo_nadrzedne"] == ksiazka.pk
    assert DOI_KSIAZKI in response.content.decode()


@pytest.mark.django_db
def test_brak_ksiazki_o_doi_nadrzednym_komunikat(importer_client, sesja_rozdzialu):
    response = _krok_zrodla(importer_client, sesja_rozdzialu)
    assert response.context["wydawnictwo_nadrzedne_obj"] is None
    assert "Nie ma jej w BPP" in response.content.decode()


@pytest.mark.django_db
def test_wybor_redaktora_ma_pierwszenstwo_przed_doi(importer_client, sesja_rozdzialu):
    baker.make(Wydawnictwo_Zwarte, doi=DOI_KSIAZKI)
    wybrana = baker.make(Wydawnictwo_Zwarte, tytul_oryginalny="Inna książka")
    sesja_rozdzialu.wydawnictwo_nadrzedne = wybrana
    sesja_rozdzialu.save()
    response = _krok_zrodla(importer_client, sesja_rozdzialu)
    assert response.context["wydawnictwo_nadrzedne_obj"] == wybrana
