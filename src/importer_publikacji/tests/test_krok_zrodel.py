"""Krok 2 „Sprawdź w innych źródłach” (zaraz po pobraniu danych).

Zastąpił krok „Sprawdź w PBN” przed przeglądem: odpowiednik w PBN wybiera
się na początku, a redaktor decyduje, czy wziąć dane z PBN, czy zostawić
źródło i uzupełnić z PBN tylko braki.
"""

from unittest.mock import patch

import pytest
from django.urls import reverse
from model_bakery import baker

from importer_publikacji.models import KLUCZ_ZRODLA_SPRAWDZONE, ImportSession
from pbn_api.models import Publication

from .test_fd512_laczenie_zrodel import PRACA_PBN, _praca_pbn

Status = ImportSession.Status


def _sesja(importer_user, provider_name="CrossRef", status=Status.FETCHED, **kw):
    kw.setdefault("matched_data", {})
    return ImportSession.objects.create(
        created_by=importer_user,
        provider_name=provider_name,
        identifier="10.1234/test",
        status=status,
        raw_data={},
        normalized_data={
            "doi": "10.1234/test",
            "title": "Praca z CrossRef",
            "year": 2024,
            "authors": [{"family": "Nowak", "given": "Jan"}],
        },
        **kw,
    )


def _url(nazwa, sesja):
    return reverse(f"importer_publikacji:{nazwa}", kwargs={"session_id": sesja.pk})


@pytest.fixture
def praca_w_pbn(db):
    return baker.make(
        Publication,
        mongoId=PRACA_PBN,
        status="ACTIVE",
        versions=_praca_pbn()["versions"],
    )


# --- Kolejność kroków -----------------------------------------------------------


@pytest.mark.django_db
def test_po_pobraniu_krok_2_potem_weryfikacja(importer_user):
    sesja = _sesja(importer_user)
    assert sesja.get_continue_url() == _url("zrodla", sesja)
    sesja.matched_data[KLUCZ_ZRODLA_SPRAWDZONE] = True
    assert sesja.get_continue_url() == _url("verify", sesja)


@pytest.mark.django_db
def test_patent_pomija_krok_2(importer_user):
    sesja = _sesja(importer_user, rodzaj_rekordu=ImportSession.RodzajRekordu.PATENT)
    assert sesja.get_continue_url() == _url("verify", sesja)


@pytest.mark.django_db
@pytest.mark.parametrize("provider", ["CrossRef", "PBN"])
def test_po_punktacji_przeglad(importer_client, importer_user, provider):
    sesja = _sesja(importer_user, provider, status=Status.AUTHORS_MATCHED)
    tresc = importer_client.post(
        _url("punktacja", sesja), {"punkty_kbn": "20"}
    ).content.decode()
    sesja.refresh_from_db()
    assert sesja.status == Status.PUNKTACJA
    assert sesja.get_continue_url() == _url("review", sesja)
    assert "Sprawdź w innych źródłach" not in tresc
    assert "Przegląd końcowy" in tresc


@pytest.mark.django_db
def test_stary_status_kroku_pbn_prowadzi_do_przegladu(importer_user):
    sesja = _sesja(importer_user, status=Status.PBN_CHECK)
    assert sesja.get_continue_url() == _url("review", sesja)


@pytest.mark.django_db
def test_stary_adres_kroku_pbn_prowadzi_do_kroku_2(importer_client, importer_user):
    sesja = _sesja(importer_user, status=Status.PUNKTACJA)
    odp = importer_client.get(_url("pbn", sesja))
    assert odp.status_code == 302
    assert odp.url == _url("zrodla", sesja)


# --- Krok 2 ------------------------------------------------------------------------


@pytest.mark.django_db
def test_dalej_prowadzi_do_weryfikacji(importer_client, importer_user):
    sesja = _sesja(importer_user)
    tresc = importer_client.post(
        _url("zrodla", sesja), HTTP_HX_REQUEST="true"
    ).content.decode()
    sesja.refresh_from_db()
    assert sesja.matched_data[KLUCZ_ZRODLA_SPRAWDZONE] is True
    assert "Dane pracy" in tresc


@pytest.mark.django_db
def test_niezalogowany_widzi_logowanie_i_dalej(importer_client, importer_user):
    sesja = _sesja(importer_user)
    tresc = importer_client.get(
        _url("zrodla", sesja), HTTP_HX_REQUEST="true"
    ).content.decode()
    assert "Sprawdź w innych źródłach" in tresc
    assert "Zaloguj się do PBN" in tresc
    assert "Dalej" in tresc


@pytest.mark.django_db
def test_odpowiednik_porownanie_i_dwa_wybory(
    importer_client, importer_user, praca_w_pbn
):
    sesja = _sesja(importer_user, matched_data={"pbn_mongo_id": PRACA_PBN})
    with patch(
        "importer_publikacji.views.pbn_search._search_pbn_equivalents"
    ) as szukaj:
        tresc = importer_client.get(
            _url("zrodla", sesja), HTTP_HX_REQUEST="true"
        ).content.decode()
    szukaj.assert_not_called()
    assert "porownanie-z-pbn" in tresc and "Praca z CrossRef" in tresc
    assert "Weź dane z PBN" in tresc
    assert "Zostaw CrossRef i uzupełnij z PBN" in tresc


@pytest.mark.django_db
def test_import_z_pbn_sprawdza_crossref(importer_client, importer_user):
    sesja = _sesja(importer_user, "PBN", matched_data={"pbn_mongo_id": PRACA_PBN})
    tresc = importer_client.get(
        _url("zrodla", sesja), HTTP_HX_REQUEST="true"
    ).content.decode()
    assert "Sprawdź w CrossRef" in tresc
    assert "Weź dane z PBN" not in tresc
    assert "Zaloguj się do PBN" not in tresc


@pytest.mark.django_db
def test_powrot_z_przegladu_wraca_do_przegladu(
    importer_client, importer_user, praca_w_pbn
):
    sesja = _sesja(
        importer_user, status=Status.PUNKTACJA, matched_data={"pbn_mongo_id": PRACA_PBN}
    )
    przeglad = importer_client.get(_url("review", sesja)).content.decode()
    assert "zmien-odpowiednik-pbn" in przeglad

    tresc = importer_client.get(
        _url("zrodla", sesja), HTTP_HX_REQUEST="true"
    ).content.decode()
    # Po pobraniu danych nie da się już zamienić źródła — tylko odpowiednik.
    assert "Weź dane z PBN" not in tresc
    assert "Wróć do importu" in tresc

    odp = importer_client.post(_url("zrodla", sesja), HTTP_HX_REQUEST="true")
    assert odp["HX-Redirect"] == _url("review", sesja)


# --- „Weź dane z PBN” ---------------------------------------------------------------


@pytest.mark.django_db
def test_wez_dane_z_pbn_pobiera_od_nowa_z_pbn(
    importer_client, importer_user, praca_w_pbn
):
    sesja = _sesja(importer_user, matched_data={"pbn_mongo_id": PRACA_PBN})
    baker.make("importer_publikacji.ImportedAuthor", session=sesja, order=0)
    with patch(
        "importer_publikacji.views.wizard.pbn.fetch_session_task.apply_async"
    ) as zadanie:
        odp = importer_client.post(
            _url("zrodla-z-pbn", sesja), {"mongo_id": PRACA_PBN}, HTTP_HX_REQUEST="true"
        )

    sesja.refresh_from_db()
    assert odp["HX-Redirect"] == _url("task-status", sesja)
    zadanie.assert_called_once()
    assert (sesja.provider_name, sesja.identifier) == ("PBN", PRACA_PBN)
    assert sesja.status == Status.FETCHING
    assert sesja.matched_data == {
        "poprzednie_zrodlo": {"provider": "CrossRef", "identifier": "10.1234/test"}
    }
    assert not sesja.authors.exists()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "mongo_id,status,provider",
    [
        ("inny" * 6, Status.FETCHED, "CrossRef"),
        (PRACA_PBN, Status.VERIFIED, "CrossRef"),
        (PRACA_PBN, Status.FETCHED, "PBN"),
    ],
)
def test_wez_dane_z_pbn_odmawia(
    importer_client, importer_user, mongo_id, status, provider
):
    sesja = _sesja(
        importer_user, provider, status=status, matched_data={"pbn_mongo_id": PRACA_PBN}
    )
    odp = importer_client.post(_url("zrodla-z-pbn", sesja), {"mongo_id": mongo_id})
    assert odp.status_code == 400
    sesja.refresh_from_db()
    assert sesja.provider_name == provider


@pytest.mark.django_db
def test_to_nie_ta_praca_w_kroku_2_zostaje_w_kroku_2(
    importer_client, importer_user, praca_w_pbn
):
    """Zgłoszone przy testach: „To nie ta praca” przerzucało import do kroku
    „Autorzy”, z pominięciem weryfikacji i źródła."""
    from importer_publikacji.models import ImportedAuthor

    sesja = _sesja(importer_user, matched_data={"pbn_mongo_id": PRACA_PBN})
    # Autor rozpoznany po identyfikatorze osoby z tej pracy w PBN.
    ImportedAuthor.objects.create(
        session=sesja,
        order=0,
        family_name="Nowak",
        pbn_uid="5e709189878c28a04737dc6f",
        pochodzenie={"pbn_uid": PRACA_PBN},
        match_status=ImportedAuthor.MatchStatus.AUTO_EXACT,
        matched_autor=baker.make("bpp.Autor"),
    )
    with patch(
        "importer_publikacji.views.pbn_search._operator_pbn_logged_in",
        return_value=False,
    ):
        tresc = importer_client.post(
            _url("pbn-clear", sesja), HTTP_HX_REQUEST="true"
        ).content.decode()

    sesja.refresh_from_db()
    assert sesja.status == Status.FETCHED
    assert "pbn_mongo_id" not in sesja.matched_data
    assert "Sprawdź w innych źródłach" in tresc
    assert "Dopasowanie autorów" not in tresc


@pytest.mark.django_db
def test_lista_z_pbn_ma_opcje_zadna_z_tych(importer_client, importer_user):
    """Zgłoszone przy testach: na liście rekordów z PBN brakowało wyraźnej
    opcji „to nie jest żadna z tych prac”, a przyciski były malutkie."""
    sesja = _sesja(importer_user)
    rekord = {"mongo_id": "abc123", "title": "Inna praca", "year": 2024}
    wynik = {
        "total_unique": 1,
        "grupy": [{"glowny": rekord, "duplikaty": []}],
        "error": None,
        "needs_auth": False,
    }
    with (
        patch(
            "importer_publikacji.views.pbn_search._operator_pbn_logged_in",
            return_value=True,
        ),
        patch(
            "importer_publikacji.views.pbn_search._search_pbn_equivalents",
            return_value=wynik,
        ),
    ):
        tresc = importer_client.get(
            _url("zrodla", sesja), HTTP_HX_REQUEST="true"
        ).content.decode()

    assert "Wybierz jako odpowiednik" in tresc
    assert "Żadna z tych prac" in tresc
    assert "button tiny" not in tresc


# --- Ręczne wskazanie odpowiednika (PBN UID albo link) ---------------------------

UID = "5e7099a246e3b2194410ee03"


@pytest.mark.parametrize(
    "wpisane,oczekiwane",
    [
        (UID, UID),
        (f"  {UID.upper()} ", UID),
        (f"https://pbn.nauka.gov.pl/core/#/publication/view/{UID}/current", UID),
        ("10.1234/abc", None),
        ("", None),
        (UID + "0", None),  # 25 znaków — to nie PBN UID
    ],
)
def test_wyluskaj_pbn_uid(wpisane, oczekiwane):
    from importer_publikacji.views.pbn_search import wyluskaj_pbn_uid

    assert wyluskaj_pbn_uid(wpisane) == oczekiwane


def _wskaz_recznie(importer_client, sesja, wpisane, *, udany=True):
    def wybierz(session, user, mongo_id):
        if udany:
            session.matched_data["pbn_mongo_id"] = mongo_id
            session.save(update_fields=["matched_data"])
        return udany

    with (
        patch(
            "importer_publikacji.views.pbn_search._select_pbn_equivalent",
            side_effect=wybierz,
        ) as wybor,
        patch(
            "importer_publikacji.views.pbn_search._operator_pbn_logged_in",
            return_value=False,
        ),
    ):
        tresc = importer_client.post(
            _url("pbn-select", sesja),
            {"pbn_reczny": wpisane},
            HTTP_HX_REQUEST="true",
        ).content.decode()
    return tresc, wybor


@pytest.mark.django_db
def test_reczne_wskazanie_linkiem(importer_client, importer_user):
    sesja = _sesja(importer_user)
    link = f"https://pbn.nauka.gov.pl/core/#/publication/view/{UID}/current"
    _, wybor = _wskaz_recznie(importer_client, sesja, link)

    assert wybor.call_args.args[2] == UID
    sesja.refresh_from_db()
    assert sesja.matched_data["pbn_mongo_id"] == UID
    assert sesja.status == Status.FETCHED


@pytest.mark.django_db
def test_reczne_wskazanie_nierozpoznane(importer_client, importer_user):
    sesja = _sesja(importer_user)
    tresc, wybor = _wskaz_recznie(importer_client, sesja, "10.1234/abc")

    wybor.assert_not_called()
    assert "Nie rozpoznano PBN UID" in tresc
    sesja.refresh_from_db()
    assert "pbn_mongo_id" not in sesja.matched_data


@pytest.mark.django_db
def test_reczne_wskazanie_brak_w_pbn(importer_client, importer_user):
    sesja = _sesja(importer_user)
    tresc, _ = _wskaz_recznie(importer_client, sesja, UID, udany=False)

    assert f"Nie udało się wskazać rekordu PBN UID {UID}" in tresc
    assert "Sprawdź w innych źródłach" in tresc
    sesja.refresh_from_db()
    assert "pbn_mongo_id" not in sesja.matched_data


@pytest.mark.django_db
def test_pole_recznego_wskazania_na_liscie(importer_client, importer_user):
    sesja = _sesja(importer_user)
    wynik = {"total_unique": 0, "grupy": [], "error": None, "needs_auth": False}
    with (
        patch(
            "importer_publikacji.views.pbn_search._operator_pbn_logged_in",
            return_value=True,
        ),
        patch(
            "importer_publikacji.views.pbn_search._search_pbn_equivalents",
            return_value=wynik,
        ),
    ):
        tresc = importer_client.get(
            _url("zrodla", sesja), HTTP_HX_REQUEST="true"
        ).content.decode()

    assert 'name="pbn_reczny"' in tresc


@pytest.mark.django_db
def test_odrzucony_odpowiednik_pokazuje_tytul(importer_user):
    """Zgłoszone przy testach: przy pracy „odrzuconej jako odpowiednik” nie
    było widać, jaka to praca."""
    from django.template.loader import render_to_string

    sesja = _sesja(importer_user)
    sesja.normalized_data["zrodla_dodatkowe"] = [
        {
            "zrodlo": "PBN",
            "stan": "znaleziono",
            "identyfikator": PRACA_PBN,
            "tytul": "Odrzucona praca z PBN",
            "url": "https://pbn.nauka.gov.pl/core/#/publication/view/x/current",
            "wycofano": True,
        }
    ]
    tresc = render_to_string(
        "importer_publikacji/partials/_zrodla_danych.html", {"session": sesja}
    )
    assert "„Odrzucona praca z PBN”" in tresc
    assert f"PBN UID {PRACA_PBN}" in tresc
    assert "Sprawdź w innych źródłach" in tresc
    assert "Sprawdź w PBN" not in tresc


@pytest.mark.django_db
@pytest.mark.parametrize(
    "mongo_id",
    ["../../api/v1/other?x=1", "abc", UID + "&x=1", UID + "/", ""],
)
def test_ukryte_mongo_id_jest_sprawdzane(importer_client, importer_user, mongo_id):
    """Ukryte pole ``mongo_id`` (wybór z listy) trafiało wprost do ścieżki
    API PBN — teraz jak pole ręczne: tylko 24 znaki szesnastkowe."""
    sesja = _sesja(importer_user)
    with patch("importer_publikacji.views.pbn_search._select_pbn_equivalent") as wybor:
        tresc = importer_client.post(
            _url("pbn-select", sesja),
            {"mongo_id": mongo_id},
            HTTP_HX_REQUEST="true",
        ).content.decode()
    wybor.assert_not_called()
    assert "Niepoprawny PBN UID" in tresc
