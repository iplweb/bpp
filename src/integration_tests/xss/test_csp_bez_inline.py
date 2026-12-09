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
import re
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser

import pytest
from django.urls import reverse
from model_bakery import baker

from integration_tests.xss.ladunki import PREFIKS
from integration_tests.xss.strony import STRONY_PUBLICZNE, parametry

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


#: Linie, z których składa się blok ``multiseek/multiseek_fields.html``
#: (django-multiseek): komentarze szablonu, zmienne z danymi (JSON) i wywołania
#: odtwarzające formularz z sesji (``registry.recreate_form``).
_MULTISEEK_KOMENTARZ = re.compile(
    r"/\* -+ \*/"
    r"|/\* Data containing the description of the form, generated server-side"
    r"|/\* After loading the document, we initialize first frame"
)
_MULTISEEK_ZMIENNA = re.compile(
    r"var (fields|ops|types|value_lists|autocompletes|removed) = (.*);"
)
#: Komunikat w apostrofach, escapowany przez autoescape (bez ' i \\).
_MULTISEEK_KOMUNIKAT = re.compile(r"var last_field_remove_message = '[^'\\\\]*';")
_MULTISEEK_STALE = {
    "$(document).ready(function () {",
    "});",
    '$("#frame-0").multiseekFrame();',
    '$("#frame-0").multiseekFrame("addField");',
    '$("#formsSelector").show();',
    '$("#formsSelector").hide();',
    "if (window.Foundation) {",
    "}",
}
_MULTISEEK_WYWOLANIE = re.compile(
    r"\$\('#frame-\d+'\)\.multiseekFrame\('(addField|addFrame)', (.*)\);?"
)
_MULTISEEK_SORTOWANIE = re.compile(
    r'\$\("select\[name=\w+\] option"\)\.eq\(\d+\)\.prop\("selected", true\);?'
    r'|\$\("input\[name=\w+\]"\)\.attr\("checked", true\);?'
    r'|\$\("input\[name=\w+\]"\)\.next\(\)\.toggleClass\("checked", true\);?'
)


def _jest_json(tekst):
    try:
        json.loads(tekst)
    except ValueError:
        return False
    return True


def blok_multiseek(tresc):
    """Czy skrypt to DOKŁADNIE blok z multiseek_fields.html — każda linia
    pasuje do znanego wzorca, a dane są czystym JSON-em (bez dopisanego
    kodu)."""
    if "Data containing the description of the form" not in tresc:
        return False
    for linia in tresc.splitlines():
        linia = linia.strip()
        if not linia or linia in _MULTISEEK_STALE:
            continue
        if _MULTISEEK_KOMENTARZ.fullmatch(linia) or _MULTISEEK_KOMUNIKAT.fullmatch(
            linia
        ):
            continue
        if (m := _MULTISEEK_ZMIENNA.fullmatch(linia)) and _jest_json(m.group(2)):
            continue
        if (m := _MULTISEEK_WYWOLANIE.fullmatch(linia)) and _jest_json(
            "[" + m.group(2) + "]"
        ):
            continue
        if _MULTISEEK_SORTOWANIE.fullmatch(linia):
            continue
        return False
    return True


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
WYJATKI = {
    "multiseek_fields": Wyjatek(
        powod=(
            "multiseek/multiseek_fields.html z pakietu django-multiseek: opis"
            " pól i odtworzenie formularza z sesji jako kod JS generowany po"
            " stronie serwera (registry.recreate_form)"
        ),
        strony=frozenset(
            {
                "wyszukiwarka",
                "wyszukiwarka z odbitym ?q",
                "wyszukiwarka — formularz z sesji",
            }
        ),
        pasuje=blok_multiseek,
    ),
}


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


BLOK_MULTISEEK = """
    /* ------------------------------------------------------------------ */
    /* Data containing the description of the form, generated server-side
     /* ------------------------------------------------------------------ */

    var fields = ["Tytu\\u0142", "Rok"];
    var ops = {"Rok": ["r\\u00f3wne"]};
    var types = {};
    var value_lists = {};
    var autocompletes = {};
    var last_field_remove_message = 'Nie można usunąć ostatniego pola.';
    var removed = ["12"];

    /* ------------------------------------------------------ */
    /* After loading the document, we initialize first frame
     /* ------------------------------------------------------ */
    $(document).ready(function () {
        $("#frame-0").multiseekFrame();
            $('#frame-0').multiseekFrame('addField', "Rok", "r\\u00f3wne", "2020", null);
        $("select[name=_ms_ordering_0] option").eq(2).prop("selected", true);
            $("#formsSelector").hide();
    });
"""


def test_skrypty_inline_pomija_wyjatek_tylko_dla_oczekiwanego_bloku():
    wyjatki = wyjatki_dla("wyszukiwarka")
    assert skrypty_inline(f"<script>{BLOK_MULTISEEK}</script>", wyjatki) == []
    # Ten sam blok poza stronami wyszukiwarki — naruszenie.
    assert skrypty_inline(f"<script>{BLOK_MULTISEEK}</script>") != []
    # Dopisany kod (w osobnej linii albo w danych) — naruszenie.
    for zmieniony in (
        BLOK_MULTISEEK.replace("var types = {};", "var types = {}; alert(1);"),
        BLOK_MULTISEEK.replace("});", "alert(1);\n});"),
        BLOK_MULTISEEK.replace('"2020", null', '"2020", null + alert(1)'),
        "/* Data containing the description of the form */ alert(1);",
    ):
        assert skrypty_inline(f"<script>{zmieniony}</script>", wyjatki) != [], zmieniony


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


@pytest.mark.parametrize(
    ("szablon", "kontekst"),
    [
        pytest.param(
            "google_analytics.html",
            {"GOOGLE_ANALYTICS_PROPERTY_ID": "G-TEST123"},
            id="google-analytics",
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
    db, client, admin_user, trujace_dane, zalogowany
):
    from multiseek.views import MULTISEEK_SESSION_KEY, MULTISEEK_SESSION_KEY_REMOVED

    from bpp.models import Rekord
    from bpp.multiseek_registry import registry

    if zalogowany:
        client.force_login(admin_user)

    pole = "Tytuł pracy"
    warunek = {
        "field": pole,
        "operator": "zawiera",
        "value": PREFIKS,
        "prev_op": None,
    }
    liczba_raportow = len(registry.report_types)
    for numer in range(liczba_raportow):
        formularz = json.dumps(
            {
                "form_data": [None, warunek, ["or", warunek]],
                "ordering": {"_ms_ordering_0": "1", "_ms_ordering_0_dir": "1"},
                "report_type": str(numer),
            }
        )
        odpowiedz = client.post(reverse("multiseek:results"), {"json": formularz})
        _sprawdz(odpowiedz, f"wyszukiwarka — wyniki, raport {numer}")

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
        client.post(
            reverse("zglos_publikacje:pdf-start"),
            {"plik": SimpleUploadedFile("praca.pdf", PDF_BAJTY, "application/pdf")},
        )
        _sprawdz(client.get(kreator + "?z_pdf=1"), "kreator — rodzaj z PDF")
