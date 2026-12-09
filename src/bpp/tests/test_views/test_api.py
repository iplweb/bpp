import json
from collections import namedtuple

import pytest
from django.test import Client
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor_Dyscyplina, Typ_Odpowiedzialnosci
from bpp.models.zrodlo import Punktacja_Zrodla
from bpp.permissions import moze_wprowadzac_dane
from bpp.tests.util import CURRENT_YEAR, any_autor, any_habilitacja, any_zrodlo
from bpp.views.api import (
    OstatniaJednostkaIDyscyplinaView,
    PunktacjaZrodlaView,
    RokHabilitacjiView,
    UploadPunktacjaZrodlaView,
    const,
)
from bpp.views.api.pbn_odpowiednik import PobierzOdpowiednikPublikacjiView
from bpp.views.api.pubmed import GetPubmedIDView, get_data_from_ncbi
from fixtures.pbn_api import pbn_pageable_json, pbn_publication_json


def test_get_data_from_ncbi(mocker):
    query = mocker.patch("pymed.PubMed.query")
    query.return_value = "123"

    res = get_data_from_ncbi("foobar")
    assert res == ["1", "2", "3"]


def test_GetPubmedIDView_post_nie_ma_tytulu(rf):
    v = GetPubmedIDView()

    req = rf.get("/", data={"t": ""})
    res = json.loads(v.post(req).content)
    assert res == dict(error=const.PUBMED_BRAK_PARAMETRU)

    req = rf.get("/", data={"t": "    "})
    res = json.loads(v.post(req).content)
    assert res == dict(error=const.PUBMED_BRAK_PARAMETRU)


def test_GetPubmedIDView_post_brak_rezultaut(rf, mocker):
    query = mocker.patch("pymed.PubMed.query")
    query.return_value = []

    v = GetPubmedIDView()

    req = rf.post("/", data={"t": "razd dwa trzy test"})
    res = json.loads(v.post(req).content)
    assert res == dict(error=const.PUBMED_PO_TYTULE_BRAK)


def test_GetPubmedIDView_post_wiele_rezultatow(rf, mocker):
    query = mocker.patch("pymed.PubMed.query")
    query.return_value = ["1", "2", "3"]

    v = GetPubmedIDView()

    req = rf.post("/", data={"t": "razd dwa trzy test"})
    res = json.loads(v.post(req).content)
    assert res == dict(error=const.PUBMED_PO_TYTULE_WIELE)


def test_GetPubmedIDView_post_jeden_rezultat(rf, mocker):
    class FakePraca:
        pubmed_id = "lel"
        doi = "lol"
        pmc_id = "pmc_id"
        title = "none"

    query = mocker.patch("pymed.PubMed.query")
    query.return_value = [FakePraca()]

    v = GetPubmedIDView()

    req = rf.post("/", data={"t": "razd dwa trzy test"})
    res = json.loads(v.post(req).content)
    assert res["doi"] == "lol"


@pytest.mark.django_db
def test_pobierz_z_pbn_po_isbn_jedna_praca(
    rf, pbn_uczelnia, pbn_client, admin_user, wydawnictwo_nadrzedne
):
    ROK = 123
    ISBN = "123"
    UID_REKORDU = "foobar"
    TYTUL_REKORDU = "Jakis tytul"

    pub1 = pbn_publication_json(
        mongoId=UID_REKORDU, year=ROK, isbn=ISBN, title=TYTUL_REKORDU
    )

    wydawnictwo_nadrzedne.isbn = ISBN
    wydawnictwo_nadrzedne.rok = ROK
    wydawnictwo_nadrzedne.tytul_oryginalny = TYTUL_REKORDU
    wydawnictwo_nadrzedne.save()

    req = rf.post("/", data=dict(isbn=ISBN, rok="2021", tytul_oryginalny=TYTUL_REKORDU))
    req.user = admin_user
    # Multi-hosted: jawnie ustawiamy uczelnię requestu (NIE ma get_default).
    req._uczelnia = pbn_uczelnia

    pbn_client.transport.return_values["/api/v1/search/publications?size=10"] = (
        pbn_pageable_json([pub1])
    )
    pbn_client.transport.return_values[f"/api/v1/publications/id/{UID_REKORDU}"] = pub1

    res = json.loads(PobierzOdpowiednikPublikacjiView.as_view()(req).content)

    # Rekord znaleziony; formularz nie podaje rodzaju rekordu, więc trafia
    # na listę do wyboru zamiast od razu do pola (FD#515).
    assert [k["id"] for k in res["kandydaci"]] == [UID_REKORDU]


@pytest.mark.django_db
def test_pobierz_z_pbn_po_isbn_wiele_rekordow(
    rf, pbn_uczelnia, pbn_client, admin_user, wydawnictwo_nadrzedne
):
    ROK = 123
    ISBN = "123"
    UID_REKORDU = "foobar"
    TYTUL_REKORDU = "Jakis tytul"

    pub1 = pbn_publication_json(
        mongoId=UID_REKORDU, year=ROK, isbn=ISBN, title=TYTUL_REKORDU
    )
    pub2 = pbn_publication_json(
        mongoId=UID_REKORDU + "2", year=ROK, isbn=ISBN, title=TYTUL_REKORDU
    )

    wydawnictwo_nadrzedne.isbn = ISBN
    wydawnictwo_nadrzedne.rok = ROK
    wydawnictwo_nadrzedne.tytul_oryginalny = TYTUL_REKORDU
    wydawnictwo_nadrzedne.save()

    req = rf.post("/", data=dict(isbn=ISBN, rok="2021", tytul_oryginalny=TYTUL_REKORDU))
    req.user = admin_user
    # Multi-hosted: jawnie ustawiamy uczelnię requestu (NIE ma get_default).
    req._uczelnia = pbn_uczelnia

    pbn_client.transport.return_values["/api/v1/search/publications?size=10"] = (
        pbn_pageable_json([pub1, pub2])
    )
    pbn_client.transport.return_values[f"/api/v1/publications/id/{UID_REKORDU}"] = pub1
    pbn_client.transport.return_values[f"/api/v1/publications/id/{UID_REKORDU}2"] = pub2

    res = json.loads(PobierzOdpowiednikPublikacjiView.as_view()(req).content)

    # Kilka rekordów PBN — nic nie jest wstawiane samo, redaktor wybiera
    # właściwy rekord z listy pod przyciskiem (FD#622, FD#515).
    assert res["status"] == "do_wyboru"
    assert "id" not in res
    assert {k["id"] for k in res["kandydaci"]} == {UID_REKORDU, UID_REKORDU + "2"}


@pytest.fixture
def ojv():
    return OstatniaJednostkaIDyscyplinaView()


def _anonim(request):
    from django.contrib.auth.models import AnonymousUser

    request.user = AnonymousUser()
    return request


def test_ostatnia_jednostka_view(autor, jednostka, rf, ojv, dyscyplina1):
    jednostka.dodaj_autora(autor)

    Autor_Dyscyplina.objects.create(
        rok=2000, autor=autor, dyscyplina_naukowa=dyscyplina1
    )

    fr = _anonim(rf.post("/", data=dict(autor_id=autor.pk, rok=2000)))
    res = ojv.post(fr)
    res = json.loads(res.content)
    assert "jednostka_id" in res
    assert "dyscyplina_id" in res


def test_ostatnia_jednostka_view_dwie_dysc(
    autor, jednostka, rf, ojv, dyscyplina1, dyscyplina2
):
    jednostka.dodaj_autora(autor)

    Autor_Dyscyplina.objects.create(
        rok=2000,
        autor=autor,
        dyscyplina_naukowa=dyscyplina1,
        subdyscyplina_naukowa=dyscyplina2,
    )

    fr = _anonim(rf.post("/", data=dict(autor_id=autor.pk, rok=2000)))
    res = ojv.post(fr)
    res = json.loads(res.content)
    assert "jednostka_id" in res
    assert "dyscyplina_id" not in res


def test_ostatnia_jednostka_view_rok_empty(autor, jednostka, rf, ojv):
    jednostka.dodaj_autora(autor)

    fr = _anonim(rf.post("/", data=dict(autor_id=autor.pk, rok="")))
    res = ojv.post(fr)
    res = json.loads(res.content)
    assert "jednostka_id" in res
    assert "dyscyplina_id" not in res


@pytest.mark.django_db
def test_ostatnia_jednostka_errors_autor_null(rf, ojv):
    fr = _anonim(rf.post("/", data=dict(autor_id="")))
    res = ojv.post(fr)
    assert json.loads(res.content)["status"] == "error"


@pytest.mark.django_db
def test_ostatnia_jednostka_errors_autor_404(rf, ojv):
    fr = _anonim(rf.post("/", data=dict(autor_id=10)))
    res = ojv.post(fr)
    assert json.loads(res.content)["status"] == "error"


@pytest.mark.django_db
def test_ostatnia_jednostka_errors_autor_404_2(rf, ojv):
    fr = _anonim(rf.post("/", data=dict(autor_id="heyyy")))
    res = ojv.post(fr)
    assert json.loads(res.content)["status"] == "error"


def test_ostatnia_jednostka_errors_autor_bez_dysc(rf, ojv, autor):
    fr = _anonim(rf.post("/", data=dict(autor_id=autor.pk)))
    res = ojv.post(fr)

    res = json.loads(res.content)
    assert res["jednostka_id"] is None
    assert res["nazwa"] is None
    assert res["status"] == "ok"


def test_ustaw_orcid_autora(csrf_exempt_django_admin_app, autor_jan_kowalski):
    ORCID = "1" * 19

    assert autor_jan_kowalski.orcid != ORCID
    csrf_exempt_django_admin_app.post(
        reverse("bpp:api_ustaw_orcid"),
        params={"autor": autor_jan_kowalski.pk, "orcid": ORCID},
    )

    autor_jan_kowalski.refresh_from_db()
    assert autor_jan_kowalski.orcid == ORCID


# =============================================================================
# Testy przeniesione z tests_legacy/test_views/test_api.py
# =============================================================================

FakeRequest = namedtuple("FakeRequest", ["POST"])


@pytest.mark.django_db
def test_rok_habilitacji_view():
    Typ_Odpowiedzialnosci.objects.get_or_create(skrot="aut.", nazwa="autor")

    a = any_autor()
    h = any_habilitacja(tytul_oryginalny="Testowa habilitacja", rok=CURRENT_YEAR)
    h.autor = a
    h.save()

    request = FakeRequest({"autor_pk": a.pk})

    rhv = RokHabilitacjiView()

    res = rhv.post(request)
    assert res.status_code == 200
    assert str(CURRENT_YEAR) in res.content.decode()
    assert json.loads(res.content)["rok"] == CURRENT_YEAR

    h.delete()  # od fazy 02 MIĘKKO
    res = rhv.post(request)
    assert res.status_code == 404
    assert "Habilitacja" in res.content.decode()

    # ⚠️ Soft-delete ZOSTAWIA wiersz, a `Praca_Habilitacyjna.autor` to O2O
    # z PROTECT — więc dopóki habilitacja siedzi w koszu, autora nie da się
    # skasować (`ProtectedError`). To NIE jest regresja: rekord nadal
    # istnieje i nie wolno go osierocić. Ten test sprawdza ścieżki 404
    # widoku, a nie semantykę kasowania, więc usuwamy habilitację trwale,
    # żeby dojść do gałęzi „nie ma autora".
    h.hard_delete()
    a.delete()
    res = rhv.post(request)
    assert res.status_code == 404
    assert "Autor" in res.content.decode()


@pytest.mark.django_db
def test_punktacja_zrodla_view():
    z = any_zrodlo()
    Punktacja_Zrodla.objects.create(zrodlo=z, rok=CURRENT_YEAR, impact_factor=50)

    res = PunktacjaZrodlaView().post(None, z.pk, CURRENT_YEAR)
    analyze = json.loads(res.content.decode(res.charset))
    assert analyze["impact_factor"] == "50.000"

    res = PunktacjaZrodlaView().post(None, z.pk, CURRENT_YEAR + 100)
    assert res.status_code == 404
    assert "Rok" in res.content.decode()


@pytest.mark.django_db
def test_punktacja_zrodla_view_404():
    res = PunktacjaZrodlaView().post(None, 1, CURRENT_YEAR)
    assert res.status_code == 404
    assert "Zrodlo" in res.content.decode()


@pytest.mark.django_db
def test_upload_punktacja_zrodla_404():
    res = UploadPunktacjaZrodlaView().post(None, 1, CURRENT_YEAR)
    assert res.status_code == 404
    assert "Zrodlo" in res.content.decode()


@pytest.mark.django_db
def test_upload_punktacja_zrodla_simple():
    z = any_zrodlo()
    fr = FakeRequest(dict(impact_factor="50.00"))
    UploadPunktacjaZrodlaView().post(fr, z.pk, CURRENT_YEAR)
    assert Punktacja_Zrodla.objects.count() == 1
    assert Punktacja_Zrodla.objects.all()[0].impact_factor == 50


@pytest.mark.django_db
def test_upload_punktacja_zrodla_overwrite():
    z = any_zrodlo()
    Punktacja_Zrodla.objects.create(rok=CURRENT_YEAR, zrodlo=z, impact_factor=50)
    fr = FakeRequest(dict(impact_factor="60.00", punkty_kbn="60"))
    res = UploadPunktacjaZrodlaView().post(fr, z.pk, CURRENT_YEAR)
    assert res.status_code == 200
    assert "exists" in res.content.decode()

    fr = FakeRequest(dict(impact_factor="60.00", overwrite="1"))
    UploadPunktacjaZrodlaView().post(fr, z.pk, CURRENT_YEAR)
    assert Punktacja_Zrodla.objects.count() == 1
    assert Punktacja_Zrodla.objects.all()[0].impact_factor == 60


# =============================================================================
# Regresja: bibliotekarze wpisują liczby z polskim przecinkiem dziesiętnym
# ("3,2"). Bez normalizacji przecinek -> kropka DecimalField wywala
# ValidationError / decimal.InvalidOperation w transakcji i zapis znika,
# a frontend dostaje 500. Patrz Rollbar: UploadPunktacjaZrodlaView.post.
# =============================================================================


@pytest.mark.django_db
def test_upload_punktacja_zrodla_przecinek_create():
    """Ścieżka create: brak wpisu Punktacja_Zrodla, wartości z przecinkiem."""
    from decimal import Decimal

    z = any_zrodlo()
    fr = FakeRequest(dict(impact_factor="3,2", punkty_kbn="12,5"))
    res = UploadPunktacjaZrodlaView().post(fr, z.pk, CURRENT_YEAR)

    assert res.status_code == 200
    assert Punktacja_Zrodla.objects.count() == 1
    pz = Punktacja_Zrodla.objects.get()
    assert pz.impact_factor == Decimal("3.2")
    assert pz.punkty_kbn == Decimal("12.5")


@pytest.mark.django_db
def test_upload_punktacja_zrodla_przecinek_overwrite():
    """Ścieżka update/overwrite: istniejący wpis, wartości z przecinkiem."""
    from decimal import Decimal

    z = any_zrodlo()
    Punktacja_Zrodla.objects.create(rok=CURRENT_YEAR, zrodlo=z, impact_factor=1)

    fr = FakeRequest(dict(impact_factor="3,2", punktacja_snip="0,125", overwrite="1"))
    res = UploadPunktacjaZrodlaView().post(fr, z.pk, CURRENT_YEAR)

    assert res.status_code == 200
    assert Punktacja_Zrodla.objects.count() == 1
    pz = Punktacja_Zrodla.objects.get()
    assert pz.impact_factor == Decimal("3.2")
    assert pz.punktacja_snip == Decimal("0.125")


@pytest.mark.django_db
def test_upload_punktacja_zrodla_niepoprawna_liczba():
    """Po normalizacji nadal śmieć -> 400 z kontekstem, nie goły 500."""
    z = any_zrodlo()
    fr = FakeRequest(dict(impact_factor="abc"))
    res = UploadPunktacjaZrodlaView().post(fr, z.pk, CURRENT_YEAR)

    assert res.status_code == 400
    assert "impact_factor" in res.content.decode()
    assert Punktacja_Zrodla.objects.count() == 0


# =============================================================================
# Regresja bezpieczeństwa: te endpointy MUSZĄ wymagać logowania.
# Bez auth dało się anonimowo zapisywać do Punktacja_Zrodla i wyciągać
# metadane autorów. Patrz: ANALYSIS.md #1 (2026-05-02).
# =============================================================================


@pytest.mark.django_db
@pytest.mark.parametrize(
    "url_name,url_kwargs,post_data",
    [
        ("bpp:api_rok_habilitacji", {}, {"autor_pk": 1}),
        (
            "bpp:api_punktacja_zrodla",
            {"zrodlo_id": 1, "rok": CURRENT_YEAR},
            {},
        ),
        (
            "bpp:api_upload_punktacja_zrodla",
            {"zrodlo_id": 1, "rok": CURRENT_YEAR},
            {"impact_factor": "50.0"},
        ),
        ("bpp:api_pubmed_id", {}, {"t": "test"}),
    ],
)
def test_api_endpoints_require_login(client, url_name, url_kwargs, post_data):
    url = reverse(url_name, kwargs=url_kwargs)
    response = client.post(url, data=post_data)

    assert response.status_code in (302, 403), (
        f"{url_name} accepts anonymous POSTs (status={response.status_code})"
    )
    if response.status_code == 302:
        assert "/accounts/login/" in response["Location"] or (
            "login" in response["Location"].lower()
        )


@pytest.mark.django_db
def test_ostatnia_jednostka_dostepna_bez_uprawnien_redaktorskich(
    client, autor, jednostka
):
    """Podpowiadanie jednostki działa dla ZALOGOWANEGO usera bez uprawnień
    redaktorskich.

    Regresja (Rollbar #1532 i ~19 bliźniaczych itemów): endpoint dostał
    ``WprowadzanieDanychRequiredMixin``, choć niczego nie mutuje — tylko czyta.
    Konsumuje go ``autorform_dependant.js`` ładowany do PUBLICZNEGO formularza
    ``zglos_publikacje``, więc każdy zgłaszający bez roli redaktora dostawał
    403 i tracił podpowiedź jednostki (po cichu — to AJAX).
    """
    jednostka.dodaj_autora(autor)

    user = baker.make("bpp.BppUser", is_staff=False, is_superuser=False)
    assert not moze_wprowadzac_dane(user)
    client.force_login(user)

    url = reverse("bpp:api_ostatnia_jednostka_i_dyscyplina")
    response = client.post(url, data={"autor_id": autor.pk, "rok": CURRENT_YEAR})

    assert response.status_code == 200
    assert json.loads(response.content)["jednostka_id"] == jednostka.pk


@pytest.mark.django_db
def test_ostatnia_jednostka_dostepna_dla_anonima(client, autor, jednostka):
    """Podpowiadanie jednostki działa dla NIEZALOGOWANEGO zgłaszającego.

    Formularz ``zglos_publikacje`` jest publiczny (``Zgloszenie_PublikacjiWizard``
    nie ma żadnej bramki logowania), więc najliczniejsza grupa jego użytkowników
    to anonimy. ``LoginRequiredMixin`` odpowiadał im 302 na login — a że to AJAX,
    ``autorform_dependant.js`` po cichu gubił podpowiedź jednostki i dyscypliny.
    """
    jednostka.dodaj_autora(autor)

    url = reverse("bpp:api_ostatnia_jednostka_i_dyscyplina")
    response = client.post(url, data={"autor_id": autor.pk, "rok": CURRENT_YEAR})

    assert response.status_code == 200
    assert json.loads(response.content)["jednostka_id"] == jednostka.pk


@pytest.mark.django_db
def test_ostatnia_jednostka_nie_wymaga_tokenu_csrf(autor, jednostka):
    """POST bez ``csrfmiddlewaretoken`` przechodzi — widok jest ``csrf_exempt``.

    CSRF chroni przed wymuszoną ZMIANĄ STANU; ten widok wyłącznie czyta i zwraca
    JSON, więc token nie wnosi ochrony, a wymaga od konsumenta dostępu do
    formularza z tokenem. Anonim na stronie serwowanej z cache'u publicznego
    świeżego tokenu mieć nie musi.
    """
    jednostka.dodaj_autora(autor)

    client = Client(enforce_csrf_checks=True)
    url = reverse("bpp:api_ostatnia_jednostka_i_dyscyplina")
    response = client.post(url, data={"autor_id": autor.pk, "rok": CURRENT_YEAR})

    assert response.status_code == 200
    assert json.loads(response.content)["jednostka_id"] == jednostka.pk


@pytest.fixture
def ukryty_autor_z_jednostka_i_dyscyplina(uczelnia, autor, jednostka, dyscyplina1):
    jednostka.dodaj_autora(autor)
    Autor_Dyscyplina.objects.create(
        rok=CURRENT_YEAR, autor=autor, dyscyplina_naukowa=dyscyplina1
    )
    uczelnia.podpowiadaj_dyscypliny = True
    uczelnia.save()
    autor.pokazuj_w_wyszukiwaniu = False
    autor.save()
    return autor


def _ostatnia_jednostka(client, autor):
    return client.post(
        reverse("bpp:api_ostatnia_jednostka_i_dyscyplina"),
        data={"autor_id": autor.pk, "rok": CURRENT_YEAR},
    )


@pytest.mark.django_db
def test_ostatnia_jednostka_ukryty_autor_dla_anonima(
    client, ukryty_autor_z_jednostka_i_dyscyplina, jednostka, dyscyplina1
):
    response = _ostatnia_jednostka(client, ukryty_autor_z_jednostka_i_dyscyplina)

    assert response.status_code == 200
    dane = json.loads(response.content)
    assert dane["status"] == "error"
    assert jednostka.nazwa not in response.content.decode()
    assert dyscyplina1.nazwa not in response.content.decode()


@pytest.mark.django_db
def test_ostatnia_jednostka_ukryty_autor_dla_redaktora(
    client,
    wprowadzanie_danych_user,
    ukryty_autor_z_jednostka_i_dyscyplina,
    jednostka,
    dyscyplina1,
):
    """Regresja ``autorform_dependant.js`` w module redakcyjnym: redaktor
    dostaje podpowiedź także dla autora ukrytego w wyszukiwaniu."""
    client.force_login(wprowadzanie_danych_user)

    response = _ostatnia_jednostka(client, ukryty_autor_z_jednostka_i_dyscyplina)

    dane = json.loads(response.content)
    assert dane["jednostka_id"] == jednostka.pk
    assert dane["dyscyplina_id"] == dyscyplina1.pk


@pytest.mark.django_db
def test_ostatnia_jednostka_wylaczony_formularz_zgloszen_403(
    client, uczelnia, autor, jednostka
):
    from bpp.models.fields import OpcjaWyswietlaniaField

    jednostka.dodaj_autora(autor)
    uczelnia.pokazuj_formularz_zglaszania_publikacji = (
        OpcjaWyswietlaniaField.POKAZUJ_NIGDY
    )
    uczelnia.save()

    response = _ostatnia_jednostka(client, autor)

    assert response.status_code == 403
    assert jednostka.nazwa not in response.content.decode()


@pytest.mark.django_db
def test_ostatnia_jednostka_wylaczony_formularz_redaktor_dostaje_dane(
    client, wprowadzanie_danych_user, uczelnia, autor, jednostka
):
    from bpp.models.fields import OpcjaWyswietlaniaField

    jednostka.dodaj_autora(autor)
    uczelnia.pokazuj_formularz_zglaszania_publikacji = (
        OpcjaWyswietlaniaField.POKAZUJ_NIGDY
    )
    uczelnia.save()
    client.force_login(wprowadzanie_danych_user)

    response = _ostatnia_jednostka(client, autor)

    assert response.status_code == 200
    assert json.loads(response.content)["jednostka_id"] == jednostka.pk


@pytest.mark.django_db
@pytest.mark.parametrize(
    "url_name,url_kwargs,post_data",
    [
        ("bpp:api_rok_habilitacji", {}, {"autor_pk": 1}),
        ("bpp:api_punktacja_zrodla", {"zrodlo_id": 1, "rok": CURRENT_YEAR}, {}),
        (
            "bpp:api_upload_punktacja_zrodla",
            {"zrodlo_id": 1, "rok": CURRENT_YEAR},
            {"impact_factor": "50.0"},
        ),
    ],
)
def test_pozostale_api_nadal_wymagaja_uprawnien_redaktorskich(
    client, url_name, url_kwargs, post_data
):
    """Lustro poprzedniego testu: poluzowanie dotyczy JEDNEGO widoku.

    Bez tego nic nie broni przed przyszłym „skoro tamten odblokowaliśmy, to
    odblokujmy wszystkie" — a te trzy albo mutują dane
    (``UploadPunktacjaZrodlaView``), albo wystawiają dane redakcyjne
    konsumowane wyłącznie przez JS admina.
    """
    user = baker.make("bpp.BppUser", is_staff=False, is_superuser=False)
    assert not moze_wprowadzac_dane(user)
    client.force_login(user)

    response = client.post(reverse(url_name, kwargs=url_kwargs), data=post_data)

    assert response.status_code == 403, (
        f"{url_name} przepuszcza zalogowanego bez uprawnień redaktorskich "
        f"(status={response.status_code})"
    )


@pytest.mark.django_db
def test_upload_punktacja_zrodla_anon_does_not_write(client):
    """Najtwardszy regression test: anonim NIE może utworzyć Punktacja_Zrodla."""
    z = any_zrodlo()
    before = Punktacja_Zrodla.objects.count()

    url = reverse(
        "bpp:api_upload_punktacja_zrodla",
        kwargs={"zrodlo_id": z.pk, "rok": CURRENT_YEAR},
    )
    response = client.post(url, data={"impact_factor": "999.0"})

    assert response.status_code in (302, 403)
    assert Punktacja_Zrodla.objects.count() == before
