"""Krok kreatora wysłany bez zgodnego stanu w sesji (GlitchTip BPP-2Q).

Formularz kroku może zostać wysłany, gdy sesja nie pamięta już poprzedzających
go kroków: kreator otwarto od nowa (GET zeruje stan), zgłoszenie już zakończono
i wysłano ostatni krok ponownie, sesja wygasła, druga karta zmieniła rodzaj
publikacji. Wcześniej krok opłat kończył się wtedy błędem 500 (``KeyError:
'4'``); teraz kreator wraca na początek z komunikatem.
"""

import os

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse
from model_bakery import baker

from zglos_publikacje.models import Zgloszenie_Publikacji
from zglos_publikacje.storage import zglos_tmp_dir
from zglos_publikacje.views import (
    KOMUNIKAT_LINK_POPRAWY_NIEAKTUALNY,
    KOMUNIKAT_NIEZGODNY_KROK,
)

PDF_PATH = os.path.join(os.path.dirname(__file__), "example.pdf")
CURRENT_STEP = "zgloszenie__publikacji_wizard-current_step"

DANE_KROKOW = {
    "0": {"0-rodzaj": "ARTYKUL"},
    "1": {"1-forma_dostepu": "OTWARTY"},
    "2": {
        "2-tytul_oryginalny": "Test",
        "2-rok": "2020",
        "2-email": "test@test.pl",
        "2-strona_www": "https://example.com/",
    },
    "4": {"4-opl_pub_cost_free": "true"},
}


@pytest.fixture
def url():
    return reverse("zglos_publikacje:nowe_zgloszenie")


@pytest.fixture
def dane_krokow(autor_jan_kowalski, aktualna_jednostka, typy_odpowiedzialnosci):
    return {
        **DANE_KROKOW,
        "3": {
            "3-TOTAL_FORMS": "1",
            "3-INITIAL_FORMS": "0",
            "3-0-autor": str(autor_jan_kowalski.pk),
            "3-0-jednostka": str(aktualna_jednostka.pk),
            "3-0-rok": "2020",
        },
    }


def _wyslij(client, url, krok, dane=None, **extra):
    return client.post(url, {CURRENT_STEP: krok, **(dane or {}), **extra})


def _przejdz(client, url, dane_krokow, kroki):
    client.get(url)
    for krok in kroki:
        res = _wyslij(client, url, krok, dane_krokow[krok])
        assert res.status_code == 200
    return res


def _krok(res):
    return res.context["wizard"]["steps"].current


def _sprawdz_powrot(client, res, url, komunikat=KOMUNIKAT_NIEZGODNY_KROK):
    assert res.status_code == 302
    assert res.url == url
    assert [str(m) for m in get_messages(res.wsgi_request)] == [komunikat]

    po = client.get(res.url)
    assert po.status_code == 200
    # Komunikat ląduje w HTML-u strony (base.html, skrypt channelsBroadcast).
    assert komunikat[:40] in po.content.decode()
    return po


@pytest.mark.django_db
@pytest.mark.parametrize("krok", ["1", "2", "3", "4", "5", "-1", "smiec", "0/4"])
@pytest.mark.parametrize("po_get", [True, False], ids=["po-restarcie", "bez-sesji"])
def test_krok_bez_stanu_wraca_na_poczatek(
    client, uczelnia, url, dane_krokow, krok, po_get
):
    """``po_get``: kreator otwarty od nowa (stan pusty, bieżący krok 0);
    bez GET: świeża sesja, jak po wygaśnięciu poprzedniej."""
    if po_get:
        client.get(url)

    res = _wyslij(client, url, krok, dane_krokow.get(krok))

    po = _sprawdz_powrot(client, res, url)
    assert _krok(po) == "0"
    assert Zgloszenie_Publikacji.objects.count() == 0


@pytest.mark.django_db
def test_ponowne_wyslanie_ostatniego_kroku_po_zakonczeniu(
    client, uczelnia, url, dane_krokow
):
    """„Odśwież” na stronie z potwierdzeniem: nie powstaje drugie zgłoszenie."""
    _przejdz(client, url, dane_krokow, "01234")
    assert Zgloszenie_Publikacji.objects.count() == 1

    res = _wyslij(client, url, "4", dane_krokow["4"])

    _sprawdz_powrot(client, res, url)
    assert Zgloszenie_Publikacji.objects.count() == 1


@pytest.mark.django_db
def test_wstecz_po_zakonczeniu_i_zglos_kolejna(client, uczelnia, url, dane_krokow):
    """Zakończone zgłoszenie → „Zgłoś kolejną” (GET) → stary krok opłat."""
    _przejdz(client, url, dane_krokow, "01234")
    client.get(url)

    res = _wyslij(client, url, "4", dane_krokow["4"])

    _sprawdz_powrot(client, res, url)
    assert Zgloszenie_Publikacji.objects.count() == 1


@pytest.mark.django_db
def test_druga_karta_zmienila_rodzaj_na_bez_oplat(client, uczelnia, url, dane_krokow):
    """Stan jest kompletny, ale krok opłat przestał obowiązywać."""
    uczelnia.wymagaj_oplatach_artykul = True
    uczelnia.wymagaj_oplatach_inne = False
    uczelnia.save()
    _przejdz(client, url, dane_krokow, "0123")
    _wyslij(client, url, "0", {"0-rodzaj": "POZOSTALE"})

    res = _wyslij(client, url, "4", dane_krokow["4"])

    _sprawdz_powrot(client, res, url)
    assert Zgloszenie_Publikacji.objects.count() == 0


@pytest.mark.django_db
def test_przeskok_do_przodu_wraca_na_poczatek(client, uczelnia, url, dane_krokow):
    """Krok 3 wysłany, gdy kreator ma dopiero krok 0."""
    _przejdz(client, url, dane_krokow, "0")

    res = _wyslij(client, url, "3", dane_krokow["3"])

    _sprawdz_powrot(client, res, url)


@pytest.mark.django_db
def test_poprzedni_krok_bez_stanu_wraca_na_poczatek(client, uczelnia, url):
    """Przycisk „Poprzedni krok” na starej stronie kroku 3."""
    client.get(url)

    res = _wyslij(client, url, "3", wizard_goto_step="2")

    _sprawdz_powrot(client, res, url)


@pytest.mark.django_db
def test_poprzedni_krok_ze_stanem_dziala(client, uczelnia, url, dane_krokow):
    _przejdz(client, url, dane_krokow, "012")

    for cel in "210":
        res = _wyslij(client, url, "3", wizard_goto_step=cel)
        assert res.status_code == 200
        assert _krok(res) == cel


@pytest.mark.django_db
def test_wstecz_przegladarki_w_trakcie_dziala(client, uczelnia, url, dane_krokow):
    """Ponowne wysłanie wcześniejszego kroku przy żywym stanie jest poprawne."""
    _przejdz(client, url, dane_krokow, "0123")

    res = _wyslij(client, url, "2", dane_krokow["2"])

    assert res.status_code == 200
    assert _krok(res) == "3"


@pytest.mark.django_db
def test_pierwszy_krok_bez_sesji_dziala(client, uczelnia, url, dane_krokow):
    res = _wyslij(client, url, "0", dane_krokow["0"])

    assert res.status_code == 200
    assert _krok(res) == "1"


@pytest.mark.django_db
def test_brak_management_form_nadal_400(client, uczelnia, url):
    assert client.post(url, {"4-opl_pub_cost_free": "true"}).status_code == 400


@pytest.mark.django_db
def test_powrot_na_poczatek_nie_osieroca_plikow(
    client, uczelnia, url, dane_krokow, settings, tmp_path
):
    settings.MEDIA_ROOT = str(tmp_path)
    _przejdz(client, url, dane_krokow, "0")
    _wyslij(client, url, "1", {"1-forma_dostepu": "OGRANICZONY"})
    with open(PDF_PATH, "rb") as plik:
        _wyslij(client, url, "2", {**dane_krokow["2"], "2-pliki": plik})
    assert len(os.listdir(zglos_tmp_dir())) == 1

    res = _wyslij(client, url, "smiec")

    _sprawdz_powrot(client, res, url)
    assert os.listdir(zglos_tmp_dir()) == []


@pytest.mark.django_db
def test_pliki_z_kroku_bez_stanu_nie_sa_zapisywane(
    client, uczelnia, url, dane_krokow, settings, tmp_path
):
    settings.MEDIA_ROOT = str(tmp_path)
    client.get(url)
    with open(PDF_PATH, "rb") as plik:
        res = _wyslij(client, url, "2", {**dane_krokow["2"], "2-pliki": plik})

    _sprawdz_powrot(client, res, url)
    assert not os.path.isdir(zglos_tmp_dir()) or os.listdir(zglos_tmp_dir()) == []


@pytest.fixture
def zwrocone():
    return baker.make(
        Zgloszenie_Publikacji,
        status=Zgloszenie_Publikacji.Statusy.WYMAGA_ZMIAN,
        kod_do_edycji="b5d4c8a0-0f2e-4a7c-9d3b-6f1f2f7c1a11",
        tytul_oryginalny="Przed poprawką",
        rok=2020,
        email="test@test.pl",
        rodzaj_zglaszanej_publikacji=Zgloszenie_Publikacji.Rodzaje.ARTYKUL,
        forma_dostepu=Zgloszenie_Publikacji.FormyDostepu.OTWARTY,
    )


@pytest.fixture
def url_edycji(zwrocone):
    return reverse(
        "zglos_publikacje:edycja_zgloszenia",
        kwargs={"kod_do_edycji": zwrocone.kod_do_edycji},
    )


@pytest.mark.django_db
def test_edycja_bez_stanu_wraca_na_poczatek_edycji(
    client, uczelnia, url_edycji, dane_krokow, zwrocone
):
    client.get(url_edycji)

    res = _wyslij(client, url_edycji, "4", dane_krokow["4"])

    po = _sprawdz_powrot(client, res, url_edycji)
    assert _krok(po) == "0"
    zwrocone.refresh_from_db()
    assert zwrocone.status == Zgloszenie_Publikacji.Statusy.WYMAGA_ZMIAN


@pytest.mark.django_db
def test_edycja_ponowne_wyslanie_po_zakonczeniu(
    client, uczelnia, url_edycji, dane_krokow, zwrocone
):
    """Po poprawce link jest zużyty (GET → 404), więc nie ma „początku
    kreatora”: zamiast 404 strona główna z wyjaśnieniem."""
    _przejdz(client, url_edycji, dane_krokow, "01234")
    zwrocone.refresh_from_db()
    assert zwrocone.status == Zgloszenie_Publikacji.Statusy.PO_ZMIANACH

    res = _wyslij(client, url_edycji, "4", dane_krokow["4"])

    assert res.status_code == 302
    assert res.url == "/"
    assert [str(m) for m in get_messages(res.wsgi_request)] == [
        KOMUNIKAT_LINK_POPRAWY_NIEAKTUALNY
    ]
    assert Zgloszenie_Publikacji.objects.count() == 1
    po = client.get("/", follow=True)
    assert KOMUNIKAT_LINK_POPRAWY_NIEAKTUALNY[:40] in po.content.decode()
