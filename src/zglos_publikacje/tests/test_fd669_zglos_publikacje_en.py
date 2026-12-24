"""FD 669: kreator „Zgłoś publikację” i maile do zgłaszającego po angielsku.

Kreator w wersji angielskiej nie może zostawić polskich tekstów (etykiety,
podpowiedzi, przyciski, „Krok X z Y”). Zgłoszenie zapamiętuje język strony,
na której je złożono — w nim idą maile do zgłaszającego, także te wysyłane
później z panelu (zwrot do poprawy, przyjęcie). Mail do redakcji zostaje po
polsku.
"""

import re
from html.parser import HTMLParser
from unittest.mock import patch

import pytest
from django.conf import settings
from django.core import mail
from django.db import transaction
from django.urls import reverse
from model_bakery import baker

from import_common.grobid import parsuj_tei
from import_common.tests.grobid_tei_przyklad import TEI_ARTYKUL
from zglos_publikacje.models import Zgloszenie_Publikacji
from zglos_publikacje.powiadomienia import oznacz_jako_przyjete
from zglos_publikacje.tests import test_zglos_od_pdf as od_pdf
from zglos_publikacje.tests.test_zglos_od_pdf import (  # noqa: F401 — fikstury
    bez_sieci,
    grobid,
    kowalski_uczelni,
    zalogowany,
)
from zglos_publikacje.tests.test_zglos_publikacje import (
    EMAIL_ZGLASZAJACEGO,
    _autor_uczelni_do_zgloszenia,
    _krok0_rodzaj,
    _krok1_dostep,
    _krok2_dane,
    _zrob_submit_calego_formularza,
)

POLSKIE_LITERY = re.compile(r"[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]")


class _TekstFormularza(HTMLParser):
    """Widoczny tekst i atrybuty dla użytkownika z ``<form id="form-container">``
    (bez skryptów i wartości pól)."""

    ATRYBUTY = ("title", "placeholder", "aria-label")

    def __init__(self):
        super().__init__()
        self.glebokosc = 0
        self.w_skrypcie = False
        self.teksty = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form" and attrs.get("id") == "form-container":
            self.glebokosc = 1
            return
        if self.glebokosc:
            if tag == "form":
                self.glebokosc += 1
            if tag == "script":
                self.w_skrypcie = True
            for nazwa in self.ATRYBUTY:
                if attrs.get(nazwa):
                    self.teksty.append(attrs[nazwa])

    def handle_endtag(self, tag):
        if tag == "script":
            self.w_skrypcie = False
        if self.glebokosc and tag == "form":
            self.glebokosc -= 1

    def handle_data(self, data):
        if self.glebokosc and not self.w_skrypcie and data.strip():
            self.teksty.append(data.strip())


def _polskie_teksty(strona):
    parser = _TekstFormularza()
    parser.feed(strona.content.decode("utf-8"))
    return [t for t in parser.teksty if POLSKIE_LITERY.search(t)]


@pytest.fixture
def po_angielsku(webtest_app):
    webtest_app.set_cookie(settings.LANGUAGE_COOKIE_NAME, "en")
    return webtest_app


def _start(webtest_app):
    return webtest_app.get(reverse("zglos_publikacje:nowe_zgloszenie"))


@pytest.mark.django_db
def test_krok_rodzaju_po_angielsku(po_angielsku, uczelnia):
    strona = _start(po_angielsku)
    tresc = strona.content.decode("utf-8")
    assert "Step 1 of" in tresc
    assert "Submit a publication" in tresc
    assert "Scholarly monograph" in tresc
    assert "Krok " not in tresc
    assert _polskie_teksty(strona) == []


@pytest.mark.django_db
def test_krok_formy_dostepu_po_angielsku(po_angielsku, uczelnia):
    strona = _krok0_rodzaj(_start(po_angielsku))
    tresc = strona.content.decode("utf-8")
    assert "Step 2 of" in tresc
    assert "Previous step" in tresc
    assert "Poprzedni krok" not in tresc
    assert _polskie_teksty(strona) == []


@pytest.mark.django_db
@pytest.mark.parametrize("forma", ["OTWARTY", "OGRANICZONY"])
@pytest.mark.parametrize("rodzaj", ["ARTYKUL", "ROZDZIAL", "POZOSTALE"])
def test_krok_danych_po_angielsku(po_angielsku, uczelnia, rodzaj, forma):
    uczelnia.pytaj_o_zgode_na_publikacje_pelnego_tekstu = True
    uczelnia.save()

    strona = _krok1_dostep(_krok0_rodzaj(_start(po_angielsku), rodzaj), forma)
    tresc = strona.content.decode("utf-8")
    assert "Step 3 of" in tresc
    for etykieta in ("Original title", "Year", "Submitter"):
        assert etykieta in tresc, etykieta
    assert _polskie_teksty(strona) == []


@pytest.mark.django_db
def test_bledy_kroku_danych_po_angielsku(po_angielsku, uczelnia):
    strona = _krok1_dostep(_krok0_rodzaj(_start(po_angielsku)), "OGRANICZONY")
    strona = _krok2_dane(strona).forms[0].submit()
    tresc = strona.content.decode("utf-8")
    assert "at least one PDF file is required" in tresc
    assert _polskie_teksty(strona) == []


def _krok_autorow(webtest_app, rodzaj="ARTYKUL"):
    strona = _krok1_dostep(_krok0_rodzaj(_start(webtest_app), rodzaj), "OTWARTY")
    return _krok2_dane(strona, strona_www="https://example.com/").forms[0].submit()


@pytest.mark.django_db
def test_krok_autorow_po_angielsku(po_angielsku, uczelnia):
    strona = _krok_autorow(po_angielsku)
    tresc = strona.content.decode("utf-8")
    assert "Step 4 of" in tresc
    assert "in the BPP database" in tresc
    assert "w bazie BPP" not in tresc
    assert _polskie_teksty(strona) == []


@pytest.mark.django_db
def test_krok_platnosci_po_angielsku(po_angielsku, uczelnia, typy_odpowiedzialnosci):
    strona = _krok_autorow(po_angielsku)
    autor, jednostka = _autor_uczelni_do_zgloszenia()
    strona.forms[0]["3-0-autor"].force_value(autor.pk)
    strona.forms[0]["3-0-jednostka"].force_value(jednostka.pk)
    strona = strona.forms[0].submit()
    tresc = strona.content.decode("utf-8")
    assert "Step 5 of" in tresc
    assert "Free of charge publication" in tresc
    assert _polskie_teksty(strona) == []


def _maile_do(adres):
    return [m for m in mail.outbox if m.to == [adres]]


@pytest.mark.django_db
def test_zgloszenie_po_angielsku_potwierdzenie_po_angielsku(
    po_angielsku, django_capture_on_commit_callbacks, typy_odpowiedzialnosci, uczelnia
):
    wynik = _zrob_submit_calego_formularza(
        po_angielsku, django_capture_on_commit_callbacks, tytul_oryginalny="Praca EN"
    )
    assert "Thank you!" in wynik.content.decode("utf-8")
    assert Zgloszenie_Publikacji.objects.get().jezyk == "en"

    (potwierdzenie,) = _maile_do(EMAIL_ZGLASZAJACEGO)
    assert "We have received your publication submission" in potwierdzenie.subject
    assert "Praca EN" in potwierdzenie.body
    assert "The Library team has been notified" in potwierdzenie.body
    assert "Dzień dobry" not in potwierdzenie.body


@pytest.mark.django_db
def test_zgloszenie_po_polsku_potwierdzenie_po_polsku(
    webtest_app, django_capture_on_commit_callbacks, typy_odpowiedzialnosci, uczelnia
):
    _zrob_submit_calego_formularza(
        webtest_app, django_capture_on_commit_callbacks, tytul_oryginalny="Praca PL"
    )
    assert Zgloszenie_Publikacji.objects.get().jezyk == "pl"

    (potwierdzenie,) = _maile_do(EMAIL_ZGLASZAJACEGO)
    assert "Otrzymaliśmy zgłoszenie publikacji" in potwierdzenie.subject
    assert "Dzień dobry" in potwierdzenie.body


@pytest.mark.django_db
def test_mail_do_redakcji_po_polsku_dla_zgloszenia_po_angielsku(
    po_angielsku,
    django_capture_on_commit_callbacks,
    typy_odpowiedzialnosci,
    uczelnia,
    settings,
):
    settings.ADMINS = []
    from django.contrib.auth.models import Group

    from bpp.const import GR_ZGLOSZENIA_PUBLIKACJI
    from bpp.models import BppUser

    redaktor = baker.make(BppUser, email="redakcja@example.com")
    redaktor.groups.add(Group.objects.get_or_create(name=GR_ZGLOSZENIA_PUBLIKACJI)[0])

    _zrob_submit_calego_formularza(po_angielsku, django_capture_on_commit_callbacks)

    (do_redakcji,) = _maile_do("redakcja@example.com")
    assert do_redakcji.subject.startswith("Zgłoszenie publikacji z dnia")
    assert "Dzień dobry" in do_redakcji.body


def _zgloszenie(jezyk):
    return baker.make(
        Zgloszenie_Publikacji,
        tytul_oryginalny="Praca do poprawy",
        email=EMAIL_ZGLASZAJACEGO,
        rok=2024,
        rodzaj_zglaszanej_publikacji=1,
        status=Zgloszenie_Publikacji.Statusy.NOWY,
        jezyk=jezyk,
    )


def _zwroc(admin_client, zgloszenie, monkeypatch):
    monkeypatch.setattr(transaction, "on_commit", lambda func, *a, **kw: func())
    url = reverse(
        "admin:zglos_publikacje_zgloszenie_publikacji_zwroc", args=[zgloszenie.pk]
    )
    odpowiedz = admin_client.post(url, {"przyczyna_zwrotu": "Uzupełnij DOI"})
    assert odpowiedz.status_code == 302
    (wiadomosc,) = _maile_do(EMAIL_ZGLASZAJACEGO)
    return wiadomosc


@pytest.mark.django_db
def test_zwrot_z_panelu_po_angielsku_dla_zgloszenia_en(
    admin_client, uczelnia, monkeypatch
):
    zgloszenie = _zgloszenie("en")
    wiadomosc = _zwroc(admin_client, zgloszenie, monkeypatch)

    assert wiadomosc.subject.startswith("Request for corrections")
    assert "Uzupełnij DOI" in wiadomosc.body
    assert "please" in wiadomosc.body.lower()
    assert "Dzień dobry" not in wiadomosc.body
    zgloszenie.refresh_from_db()
    # Link z maila przełącza stronę na angielski i prowadzi do poprawy.
    adres = reverse(
        "zglos_publikacje:edycja_zgloszenia", args=[zgloszenie.kod_do_edycji]
    )
    assert "/jezyk/?language=en&next=" + adres in wiadomosc.body


@pytest.mark.django_db
@pytest.mark.parametrize("jezyk", ["", "pl", "de"])
def test_zwrot_z_panelu_po_polsku_dla_zgloszenia_pl(
    admin_client, uczelnia, monkeypatch, jezyk
):
    wiadomosc = _zwroc(admin_client, _zgloszenie(jezyk), monkeypatch)
    assert wiadomosc.subject.startswith("Prośba o korektę zgłoszenia")
    assert "Dzień dobry" in wiadomosc.body


@pytest.mark.django_db
def test_powiadomienie_o_przyjeciu_po_angielsku(django_capture_on_commit_callbacks):
    from bpp.models import Wydawnictwo_Ciagle

    zgloszenie = _zgloszenie("en")
    rekord = baker.make(Wydawnictwo_Ciagle, rok=2024)
    with django_capture_on_commit_callbacks(execute=True):
        assert oznacz_jako_przyjete(zgloszenie.pk, rekord, "bpp.example.com")

    (wiadomosc,) = _maile_do(EMAIL_ZGLASZAJACEGO)
    assert "has been added to the BPP database" in wiadomosc.subject
    assert f"https://bpp.example.com{rekord.get_absolute_url()}" in wiadomosc.body


@pytest.mark.parametrize(
    "jezyk,oczekiwany", [("en", "en"), ("en-gb", "en"), ("pl", "pl"), ("", "pl")]
)
def test_jezyk_maili(jezyk, oczekiwany):
    assert Zgloszenie_Publikacji(jezyk=jezyk).jezyk_maili == oczekiwany


# --- Zgłoszenie zaczęte od pliku PDF (zalogowany, GROBID włączony) -----------


@pytest.fixture
def klient_en(client):
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
    return client


@pytest.mark.django_db
def test_ekran_pliku_pdf_po_angielsku(grobid, zalogowany, klient_en, uczelnia):
    res = klient_en.get(reverse(od_pdf.URL_KREATORA))
    tresc = res.content.decode("utf-8")
    assert "zglos_publikacje/step_pdf.html" in od_pdf._szablony(res)
    assert "Do you have a PDF file of the work?" in tresc
    assert _polskie_teksty(res) == []


@pytest.mark.django_db
def test_przebieg_pdf_po_angielsku(
    grobid, zalogowany, klient_en, uczelnia, typy_odpowiedzialnosci, kowalski_uczelni
):
    with patch(od_pdf.CROSSREF, return_value=od_pdf._z_crossref()):
        od_pdf._start(klient_en, parsuj_tei(TEI_ARTYKUL))

    # Ekran „Sprawdź dane”: powody rozpoznania też po angielsku.
    res = klient_en.get(reverse(od_pdf.URL_KREATORA) + "?z_pdf=1")
    tresc = res.content.decode("utf-8")
    assert "We have selected the type recognised from the file" in tresc
    assert "work type in CrossRef: journal-article" in tresc
    assert "Creative Commons licence" in tresc
    assert "recognised in the BPP database:" in tresc
    assert _polskie_teksty(res) == []

    res = od_pdf._wyslij(
        klient_en, "0", {"0-rodzaj": "ARTYKUL", "0-forma_dostepu": "OTWARTY"}
    )
    tresc = res.content.decode("utf-8")
    assert "The file “praca.pdf” is attached to the submission." in tresc
    assert _polskie_teksty(res) == []

    form = res.context["wizard"]["form"]
    res = od_pdf._wyslij(
        klient_en,
        "2",
        {
            "2-tytul_oryginalny": form.initial["tytul_oryginalny"],
            "2-rok": "2023",
            "2-strona_www": form.initial["strona_www"],
        },
    )
    # Krok „Autorzy” z listą z pliku.
    tresc = res.content.decode("utf-8")
    assert "The list of authors comes from the uploaded PDF file" in tresc
    assert _polskie_teksty(res) == []


@pytest.mark.django_db
def test_podpowiedz_dyscypliny_w_kroku_autorow_po_angielsku(
    app, autor_jan_kowalski, dyscyplina1, rok
):
    """Lista dyscyplin w kroku „Autorzy”: komunikaty i nazwy angielskie."""
    import json

    from bpp.models import Autor_Dyscyplina

    app.set_cookie(settings.LANGUAGE_COOKIE_NAME, "en")
    url = reverse("bpp:dyscyplina-naukowa-przypisanie-autocomplete")

    res = app.get(url, {"forward": json.dumps({"autor": str(autor_jan_kowalski.pk)})})
    assert res.json["results"][0]["text"] == "Specify the year"

    dane = {"autor": str(autor_jan_kowalski.pk), "rok": rok}
    res = app.get(url, {"forward": json.dumps(dane)})
    assert res.json["results"][0]["text"] == f"No assignment for {rok}"

    dyscyplina1.nazwa_en = "Discipline in English"
    dyscyplina1.save()
    Autor_Dyscyplina.objects.create(
        autor=autor_jan_kowalski, rok=rok, dyscyplina_naukowa=dyscyplina1
    )
    res = app.get(url, {"forward": json.dumps(dane)})
    assert [r["text"] for r in res.json["results"]] == ["Discipline in English"]
