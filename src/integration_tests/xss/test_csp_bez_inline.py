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

from html.parser import HTMLParser

import pytest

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
}


#: Skrypty inline, których na razie nie da się usunąć po stronie BPP:
#: fragment treści skryptu -> powód. Dopisując wyjątek, dopisz go też do
#: dokumentacji (docs/administrator/zaawansowane.md).
WYJATKI = {
    "Data containing the description of the form": (
        "multiseek/multiseek_fields.html z pakietu django-multiseek: opis pól"
        " i odtworzenie formularza z sesji jako kod JS generowany po stronie"
        " serwera (registry.recreate_form)"
    ),
}


class _Zbieracz(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.naruszenia = []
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
            if tresc and not any(wzor in tresc for wzor in WYJATKI):
                self.naruszenia.append(f"<script>{tresc[:120]!r}")
            self._w_skrypcie = None


def skrypty_inline(html):
    """Lista skryptów inline, handlerów ``on*`` i linków ``javascript:``."""
    zbieracz = _Zbieracz()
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


def test_skrypty_inline_pomija_wyjatki():
    wzor = next(iter(WYJATKI))
    assert skrypty_inline(f"<script>/* {wzor} */ var x = 1;</script>") == []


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
    naruszenia = skrypty_inline(odpowiedz.content.decode("utf-8", errors="replace"))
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
