"""Strony publiczne bez skryptów inline — warunek włączenia ostrej CSP.

Ostra polityka (``django_bpp.csp.zaostrz_polityke``) nie ma w ``script-src``
ani ``'unsafe-inline'``, ani ``'unsafe-eval'``. Gdyby kiedyś przeszła
z Report-Only w tryb wymuszający, przeglądarka zablokowałaby na stronach
publicznych każdy ``<script>`` z treścią, każdy handler ``on*=`` i każdy
link ``javascript:``. Ten test pobiera wyrenderowane strony publiczne
(lista z ``strony.py``) i pilnuje, żeby takich rzeczy w nich nie było.

Nie wykonuje JavaScriptu — ``eval``/``new Function`` w plikach statycznych
wyłapałyby dopiero raporty ostrej polityki z przeglądarek.

Znane, świadomie zostawione wyjątki: :data:`WYJATKI` (opis w
docs/administrator/zaawansowane.md, sekcja o ostrej polityce).
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser

import pytest
from django.urls import reverse
from model_bakery import baker

from integration_tests.xss.ladunki import PREFIKS
from integration_tests.xss.strony import (
    STRONY_PUBLICZNE,
    STRONY_ZALOGOWANE,
    parametry,
)

#: Typy ``<script>``, których przeglądarka nie wykonuje jako JS (bloki danych,
#: np. ``json_script``) albo które ostra polityka dopuszcza osobnym słowem
#: kluczowym (``'inline-speculation-rules'``).
TYPY_NIEWYKONYWANE = {
    "application/json",
    "application/ld+json",
    "speculationrules",
    "text/template",
    "text/x-template",
    # django-autocomplete-light: konfiguracja „forward” jako dane JSON.
    "text/dal-forward-conf",
}


@dataclass(frozen=True)
class Wyjatek:
    powod: str
    #: Strony (``Strona.nazwa`` z ``strony.py``), na których wyjątek obowiązuje.
    strony: frozenset
    #: Funkcja: treść skryptu -> czy to dokładnie oczekiwany blok.
    pasuje: Callable


#: Skrypty inline, których na razie nie da się usunąć po stronie BPP. Wyjątek
#: obowiązuje tylko na wymienionych stronach i tylko dla bloku o dokładnie
#: oczekiwanej postaci. Dopisując wyjątek, dopisz go też do dokumentacji
#: (docs/administrator/zaawansowane.md).
WYJATKI = {}


@pytest.fixture
def trujace_dane(trujace_dane_z_modulu):
    """Dane budowane raz na moduł (patrz ``xss/conftest.py``)."""
    return trujace_dane_z_modulu


@pytest.fixture
def uczelnia(trujace_dane):
    """Uczelnia z danych modułowych. Zwykła fikstura szuka uczelni po skrócie,
    który w danych modułowych jest zatruty — założyłaby drugą z tym samym
    ``Site`` (IntegrityError)."""
    return trujace_dane.uczelnia


def wyjatki_dla(nazwa_strony):
    return [w for w in WYJATKI.values() if nazwa_strony in w.strony]


class _Zbieracz(HTMLParser):
    def __init__(self, wyjatki):
        super().__init__(convert_charrefs=True)
        self.naruszenia = []
        self.wyjatki = wyjatki
        self._w_skrypcie = None

    def handle_starttag(self, tag, attrs):
        atrybuty = dict(attrs)
        for nazwa, wartosc in attrs:
            if nazwa.startswith("on"):
                self.naruszenia.append(f"<{tag} {nazwa}={wartosc!r}>")
            elif nazwa in ("href", "src", "action", "formaction") and (
                wartosc or ""
            ).strip().lower().startswith("javascript:"):
                self.naruszenia.append(f"<{tag} {nazwa}={wartosc!r}>")
        if tag == "script":
            typ = (atrybuty.get("type") or "").strip().lower()
            if "src" not in atrybuty and typ not in TYPY_NIEWYKONYWANE:
                self._w_skrypcie = []

    def handle_data(self, data):
        if self._w_skrypcie is not None:
            self._w_skrypcie.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self._w_skrypcie is not None:
            tresc = "".join(self._w_skrypcie).strip()
            if tresc and not any(w.pasuje(tresc) for w in self.wyjatki):
                self.naruszenia.append(f"<script>{tresc[:120]!r}")
            self._w_skrypcie = None


def skrypty_inline(html, wyjatki=()):
    """Lista skryptów inline, handlerów ``on*`` i linków ``javascript:``
    (poza podanymi wyjątkami)."""
    zbieracz = _Zbieracz(wyjatki)
    zbieracz.feed(html)
    zbieracz.close()
    return zbieracz.naruszenia


def test_skrypty_inline_wykrywa():
    html = (
        '<script>alert(1)</script><script src="/a.js"></script>'
        '<script type="application/json">{"a": 1}</script>'
        '<a href="javascript:void(0)">x</a><button onclick="f()">y</button>'
        "<script>  </script>"
    )
    wynik = skrypty_inline(html)
    assert len(wynik) == 3
    assert "alert(1)" in wynik[0]


@pytest.mark.parametrize("zalogowany", [False, True], ids=["anonim", "admin"])
@pytest.mark.parametrize("strona", parametry(STRONY_PUBLICZNE, serwer=True))
def test_strona_publiczna_bez_skryptow_inline(
    db, client, admin_user, trujace_dane, request, strona, zalogowany
):
    for nazwa in strona.fikstury:
        request.getfixturevalue(nazwa)
    if zalogowany:
        # Zalogowany (superużytkownik) widzi dodatkowe elementy stron
        # publicznych: menu redakcji, ostrzeżenie o wygaśnięciu sesji,
        # kanały powiadomień.
        client.force_login(admin_user)
    url = strona.url(trujace_dane)
    odpowiedz = client.get(url, follow=True)
    assert odpowiedz.status_code == 200, f"{strona.nazwa} ({url})"
    naruszenia = skrypty_inline(
        odpowiedz.content.decode("utf-8", errors="replace"),
        wyjatki_dla(strona.nazwa),
    )
    assert not naruszenia, f"{strona.nazwa} ({url}):\n" + "\n".join(naruszenia)


@pytest.mark.parametrize("strona", parametry(STRONY_ZALOGOWANE, serwer=True))
def test_strona_zalogowanych_bez_skryptow_inline(
    db, client, admin_user, trujace_dane, strona
):
    """Strony modułów dla zalogowanych (poza ``/admin/``) — warunek
    wymuszenia ostrej CSP poza panelem administracyjnym."""
    client.force_login(admin_user)
    url = strona.url(trujace_dane)
    odpowiedz = client.get(url, follow=True)
    assert odpowiedz.status_code == 200, f"{strona.nazwa} ({url})"
    naruszenia = skrypty_inline(
        odpowiedz.content.decode("utf-8", errors="replace"),
        wyjatki_dla(strona.nazwa),
    )
    assert not naruszenia, f"{strona.nazwa} ({url}):\n" + "\n".join(naruszenia)


@pytest.mark.parametrize(
    ("szablon", "kontekst"),
    [
        pytest.param(
            "google_analytics.html",
            {"GOOGLE_ANALYTICS_PROPERTY_ID": "G-TEST123"},
            id="google-analytics",
        ),
        pytest.param(
            "umami.html",
            {"UMAMI": {"script_url": "/_licznik/s.js", "website_id": "abc"}},
            id="umami",
        ),
        pytest.param(
            "rollbar.html",
            {
                "ROLLBAR_CLIENT": {
                    "accessToken": "abc" + "123",
                    "environment": "test",
                    "codeVersion": "1.0",
                }
            },
            id="rollbar",
        ),
        pytest.param(
            "freshdesk_widget.html",
            {
                "TESTING": False,
                "FRESHDESK_WIDGET": {
                    "widget_id": "123",
                    "script_url": "/static/widget-testowy.js",
                },
            },
            id="freshdesk",
        ),
    ],
)
def test_wstawki_warunkowe_bez_skryptow_inline(db, rf, szablon, kontekst):
    """Fragmenty base.html włączane konfiguracją, których domyślne
    ustawienia testów nie renderują."""
    from django.contrib.auth.models import AnonymousUser
    from django.template.loader import render_to_string

    request = rf.get("/")
    request.user = AnonymousUser()
    html = render_to_string(szablon, kontekst, request=request)
    assert "<script" in html
    assert not skrypty_inline(html), skrypty_inline(html)


# ---------------------------------------------------------------------------
# Warianty stron, których nie da się opisać samym adresem GET: formularz
# wyszukiwarki odtworzony z sesji, wyniki po wysłaniu formularza (każdy typ
# raportu, panel ręcznie usuniętych) i kolejne kroki kreatora zgłoszeń.
# ---------------------------------------------------------------------------


def _sprawdz(odpowiedz, nazwa):
    assert odpowiedz.status_code == 200, nazwa
    html = odpowiedz.content.decode("utf-8", errors="replace")
    naruszenia = skrypty_inline(html, wyjatki_dla(nazwa))
    assert not naruszenia, f"{nazwa}:\n" + "\n".join(naruszenia)


@pytest.mark.parametrize("zalogowany", [False, True], ids=["anonim", "admin"])
def test_wyszukiwarka_po_wyslaniu_formularza_bez_skryptow_inline(
    db, client, rf, admin_user, trujace_dane, zalogowany
):
    from django.contrib.auth.models import AnonymousUser
    from multiseek.views import MULTISEEK_SESSION_KEY, MULTISEEK_SESSION_KEY_REMOVED

    from bpp.models import Rekord
    from bpp.multiseek_registry import registry

    if zalogowany:
        client.force_login(admin_user)

    # Raporty dostępne dla tej roli — numer raportu w formularzu to indeks
    # na tej liście; numer spoza niej daje po cichu raport domyślny.
    zadanie = rf.get("/")
    zadanie.user = admin_user if zalogowany else AnonymousUser()
    raporty = registry.get_report_types(zadanie)
    assert raporty

    pole = "Tytuł pracy"
    warunek = {
        "field": pole,
        "operator": "zawiera",
        "value": PREFIKS,
        "prev_op": None,
    }
    for numer, raport in enumerate(raporty):
        formularz = json.dumps(
            {
                "form_data": [None, warunek, ["or", warunek]],
                "ordering": {"_ms_ordering_0": "1", "_ms_ordering_0_dir": "1"},
                "report_type": str(numer),
            }
        )
        odpowiedz = client.post(reverse("multiseek:results"), {"json": formularz})
        assert odpowiedz.context["report_type"] == raport.id, raport.id
        _sprawdz(odpowiedz, f"wyszukiwarka — wyniki, raport {raport.id}")

    # Panel „Pokaż, jakie” (ręcznie usunięte) i formularz odtworzony z sesji.
    sesja = client.session
    rekord = Rekord.objects.get_original(trujace_dane.ciagle)
    sesja[MULTISEEK_SESSION_KEY_REMOVED] = [list(rekord.pk)]
    sesja[MULTISEEK_SESSION_KEY] = json.dumps(
        {
            "form_data": [None, warunek],
            "ordering": {"_ms_ordering_0": "1", "_ms_ordering_0_dir": "1"},
            "report_type": "0",
        }
    )
    sesja.save()
    _sprawdz(client.get(reverse("multiseek:results")), "wyszukiwarka — wyniki")
    _sprawdz(client.get(reverse("live-results")), "wyszukiwarka — podgląd wyników")
    _sprawdz(client.get(reverse("multiseek:index")), "wyszukiwarka — formularz z sesji")


def test_kreator_zgloszenia_bez_skryptow_inline(
    db, webtest_app, uczelnia, typy_odpowiedzialnosci
):
    from bpp.models import Autor, Autor_Jednostka, Jednostka

    def sprawdz(strona, nazwa):
        naruszenia = skrypty_inline(strona.text, wyjatki_dla(nazwa))
        assert not naruszenia, f"{nazwa}:\n" + "\n".join(naruszenia)

    strona = webtest_app.get(reverse("zglos_publikacje:nowe_zgloszenie"))
    sprawdz(strona, "kreator — rodzaj")
    strona.forms[0]["0-rodzaj"] = "ARTYKUL"
    strona = strona.forms[0].submit()
    sprawdz(strona, "kreator — forma dostępu")
    strona.forms[0]["1-forma_dostepu"] = "OTWARTY"
    strona = strona.forms[0].submit()
    sprawdz(strona, "kreator — dane")
    # Błąd walidacji — ten sam krok z komunikatami błędów.
    strona = strona.forms[0].submit()
    sprawdz(strona, "kreator — dane z błędami")
    strona.forms[0]["2-tytul_oryginalny"] = "Tytuł"
    strona.forms[0]["2-rok"] = "2020"
    strona.forms[0]["2-email"] = "test@test.pl"
    strona.forms[0]["2-strona_www"] = "https://example.com/"
    strona = strona.forms[0].submit()
    sprawdz(strona, "kreator — autorzy")

    wydzial = Jednostka.objects.create(
        nazwa="Wydział zgłaszającego", skrot="WZ", uczelnia=uczelnia
    )
    jednostka = Jednostka.objects.create(
        nazwa="Jednostka zgłaszającego", skrot="JZ", uczelnia=uczelnia, parent=wydzial
    )
    autor = baker.make(Autor, imiona="Zofia", nazwisko="Zgłaszająca")
    Autor_Jednostka.objects.create(autor=autor, jednostka=jednostka)
    strona.forms[0]["3-0-autor"].force_value(autor.pk)
    strona.forms[0]["3-0-jednostka"].force_value(jednostka.pk)
    strona = strona.forms[0].submit()
    sprawdz(strona, "kreator — opłaty")


@pytest.mark.parametrize("isbn", [None, "978-83-0000-000-0"], ids=["bez", "isbn"])
def test_kreator_z_pliku_pdf_bez_skryptow_inline(
    db, client, normal_django_user, uczelnia, settings, tmp_path, isbn
):
    from unittest.mock import patch

    from django.core.files.uploadedfile import SimpleUploadedFile

    from import_common.grobid import MetadanePdf
    from import_common.tests.grobid_tei_przyklad import PDF_BAJTY

    settings.GROBID_URL = "http://grobid:8070"
    settings.ZGLOS_CAPTCHA_ENABLED = False
    settings.MEDIA_ROOT = str(tmp_path)
    normal_django_user.email = "test@test.pl"
    normal_django_user.save()
    client.force_login(normal_django_user)

    kreator = reverse("zglos_publikacje:nowe_zgloszenie")
    _sprawdz(client.get(kreator), "kreator — ekran PDF")
    with (
        patch(
            "zglos_publikacje.pdf_metadane.metadane_z_pdf",
            return_value=MetadanePdf(title="Praca", year=2023, isbn=isbn),
        ),
        patch(
            "importer_publikacji.providers.pbn._get_pbn_client",
            side_effect=ValueError("Brak konfiguracji PBN"),
        ),
        patch("importer_publikacji.zrodla._pobierz_z_crossref", return_value=None),
        patch("zglos_publikacje.rozpoznanie._szukaj_w_crossref", return_value=[]),
    ):
        wgranie = client.post(
            reverse("zglos_publikacje:pdf-start"),
            {"plik": SimpleUploadedFile("praca.pdf", PDF_BAJTY, "application/pdf")},
        )
        # Bez udanego odczytu pliku kreator pokazałby z powrotem pierwszy
        # ekran i test sprawdzałby nie tę stronę.
        assert wgranie.status_code == 200, wgranie.content
        assert wgranie.json()["ok"] is True
        odpowiedz = client.get(kreator + "?z_pdf=1")
        assert "zglos_publikacje/step_rodzaj_z_pdf.html" in [
            t.name for t in odpowiedz.templates
        ]
        _sprawdz(odpowiedz, "kreator — rodzaj z PDF")


# ---------------------------------------------------------------------------
# Baner przerwy technicznej (django-countdown): pojawia się na KAŻDEJ stronie
# opartej o base.html, gdy administrator zapowie przerwę. Szablon z pakietu
# miał skrypt inline — BPP go nadpisuje (django_countdown/countdown_banner.html).
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("w_trakcie", [False, True], ids=["zapowiedz", "w-trakcie"])
def test_baner_przerwy_bez_skryptow_inline(
    db, client, admin_user, trujace_dane, w_trakcie
):
    from datetime import timedelta

    from django.contrib.sites.models import Site
    from django.utils import timezone

    teraz = timezone.now()
    baker.make(
        "django_countdown.SiteCountdown",
        site=Site.objects.get_current(),
        countdown_time=teraz + timedelta(hours=-1 if w_trakcie else 1),
        maintenance_until=teraz + timedelta(hours=2),
    )
    if w_trakcie:
        # W trakcie przerwy stronę (z licznikiem do końca) widzi tylko
        # superużytkownik; pozostali dostają stronę blokady z pakietu.
        client.force_login(admin_user)
    odpowiedz = client.get(trujace_dane.autor.get_absolute_url())
    licznik = "maintenance-timer" if w_trakcie else "countdown-timer"
    assert licznik in odpowiedz.content.decode()
    assert "odliczanie-przerwy" in odpowiedz.content.decode()
    _sprawdz(odpowiedz, "autor z banerem przerwy")


def test_deduplikator_publikacji_trwajacy_skan_bez_skryptow_inline(
    db, client, admin_user
):
    """Gałąź „skanowanie w toku” (dawniej skrypt inline odpytujący o postęp)
    — strona z listy renderuje ją tylko przy trwającym skanie."""
    from deduplikator_publikacji.models import PublicationDuplicateScanRun

    skan = baker.make(
        PublicationDuplicateScanRun,
        status=PublicationDuplicateScanRun.Status.RUNNING,
        created_by=admin_user,
    )
    client.force_login(admin_user)
    odpowiedz = client.get(reverse("deduplikator_publikacji:duplicate_publications"))
    _sprawdz(odpowiedz, "deduplikator publikacji (skan w toku)")
    tresc = odpowiedz.content.decode("utf-8")
    assert reverse("deduplikator_publikacji:scan_status", args=[skan.pk]) in tresc
    # Plik skryptu (nazwa z hashem ManifestStaticFilesStorage).
    assert "/static/deduplikator_publikacji/js/skan-postep." in tresc
