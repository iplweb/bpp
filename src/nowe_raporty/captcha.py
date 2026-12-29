"""Captcha (ALTCHA) przed raportem dla osób niezalogowanych — jako opcja.

Włącza ją pole ``DefinicjaRaportu.captcha_dla_niezalogowanych``. Mechanizm
ten sam co przy eksporcie publikacji autora (``bpp.views.eksport_autora``):
ALTCHA liczona w przeglądarce, weryfikowana na serwerze, bez usług firm
trzecich.

Raport i jego eksporty to żądania GET (sortowanie, ``_export=xlsx``…), więc
captchy nie da się rozwiązywać „przy okazji” formularza. Zamiast tego:

1. niezalogowany bez ważnej przepustki dostaje — w miejscu raportu — stronę
   z weryfikacją,
2. po poprawnym POST-cie serwer zapisuje w sesji przepustkę i przekierowuje
   pod ten sam adres,
3. przepustka jest ważna ``NOWE_RAPORTY_CAPTCHA_WAZNOSC_MIN`` minut i na
   ``NOWE_RAPORTY_CAPTCHA_LIMIT_POBRAN`` pobrań (wyświetlenie, sortowanie
   i każdy eksport to jedno pobranie) — potem weryfikacja od nowa.

Limit pobrań jest po to, żeby jednego rozwiązania nie dało się używać bez
końca z wielu adresów IP (ciasteczko sesji można skopiować). Licznik siedzi
w cache'u (atomowy ``incr``), nie w sesji: równoległe żądania z tą samą
sesją nadpisywałyby sobie licznik sesyjny i limit by nie działał.
"""

import logging
import secrets
import time

from django import forms
from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import reverse_lazy
from django_altcha import AltchaField

from django_bpp.settings.altcha_key_guard import (
    altcha_klucz_niebezpieczny_placeholder,
)

logger = logging.getLogger(__name__)

#: Klucz przepustki w sesji: ``{"id": <losowy token>, "do": <epoch>}``.
#: Jedna przepustka na sesję — wspólna dla wszystkich raportów z captchą.
KLUCZ_SESJI = "nowe_raporty_captcha"

#: Licznik pobrań na przepustkę, gdy cache nie obsługuje liczników
#: (DummyCache w dev) — wtedy liczymy w sesji.
KLUCZ_SESJI_LICZNIK = "nowe_raporty_captcha_licznik"


def waznosc_s() -> int:
    return int(getattr(settings, "NOWE_RAPORTY_CAPTCHA_WAZNOSC_MIN", 30)) * 60


def limit_pobran() -> int:
    return int(getattr(settings, "NOWE_RAPORTY_CAPTCHA_LIMIT_POBRAN", 30))


def klucz_altcha_jest_placeholderem() -> bool:
    """Czy ``ALTCHA_HMAC_KEY`` to wartość jawnie znana (captcha do podrobienia)."""
    return altcha_klucz_niebezpieczny_placeholder(
        getattr(settings, "ALTCHA_HMAC_KEY", ""),
        unset_sentinel=getattr(settings, "ALTCHA_HMAC_KEY_UNSET", None),
    )


class CaptchaRaportuForm(forms.Form):
    # `auto="onload"`: weryfikacja liczy się sama od wejścia na stronę,
    # użytkownik tylko klika „Pokaż raport”.
    captcha = AltchaField(
        label="Weryfikacja",
        challengeurl=reverse_lazy("nowe_raporty:captcha_wyzwanie"),
        auto="onload",
    )


def nadaj_przepustke(request):
    request.session[KLUCZ_SESJI] = {
        "id": secrets.token_urlsafe(16),
        "do": int(time.time()) + waznosc_s(),
    }
    request.session.pop(KLUCZ_SESJI_LICZNIK, None)


def _policz_pobranie(request, przepustka) -> int:
    """Zwiększ licznik pobrań przepustki i zwróć jego nową wartość."""
    klucz = f"nowe-raporty-captcha:{przepustka['id']}"
    # ``add`` zakłada klucz z TTL tylko gdy go nie ma; ``incr`` jest atomowy.
    cache.add(klucz, 0, timeout=waznosc_s() + 60)
    try:
        return cache.incr(klucz)
    except ValueError:
        # Cache bez liczników (DummyCache w dev/testach) — licznik w sesji.
        # Mniej szczelny przy równoległych żądaniach, ale produkcja ma Redis.
        licznik = int(request.session.get(KLUCZ_SESJI_LICZNIK, 0)) + 1
        request.session[KLUCZ_SESJI_LICZNIK] = licznik
        return licznik


def zuzyj_przepustke(request) -> bool:
    """Czy żądanie ma ważną przepustkę; jeśli tak — policz jedno pobranie."""
    przepustka = request.session.get(KLUCZ_SESJI)
    if (
        not isinstance(przepustka, dict)
        or not isinstance(przepustka.get("id"), str)
        or not isinstance(przepustka.get("do"), int)
    ):
        return False
    if przepustka["do"] < time.time():
        return False
    return _policz_pobranie(request, przepustka) <= limit_pobran()


class CaptchaDlaNiezalogowanychMixin:
    """Przed raportem pokaż niezalogowanemu weryfikację ALTCHA (gdy włączona).

    Wymaga ``self.definicja`` (``RaportDostepMixin``) i musi stać w MRO za nim
    — najpierw uprawnienia do raportu, potem captcha.
    """

    captcha_template_name = "nowe_raporty/captcha.html"

    def captcha_wymagana(self, request) -> bool:
        return (
            self.definicja.captcha_dla_niezalogowanych
            and not request.user.is_authenticated
        )

    def dispatch(self, request, *args, **kwargs):
        if not self.captcha_wymagana(request):
            return super().dispatch(request, *args, **kwargs)

        if request.method == "POST":
            form = CaptchaRaportuForm(request.POST)
            if form.is_valid():
                nadaj_przepustke(request)
                # Ten sam adres (z sortowaniem / ``_export``) — tym razem GET.
                return HttpResponseRedirect(request.get_full_path())
            return self._strona_captchy(request, form)

        if zuzyj_przepustke(request):
            return super().dispatch(request, *args, **kwargs)
        return self._strona_captchy(request, CaptchaRaportuForm())

    def _strona_captchy(self, request, form):
        response = TemplateResponse(
            request,
            self.captcha_template_name,
            {
                "form": form,
                "definicja": self.definicja,
                "title": self.definicja.nazwa_wyswietlana,
                "eksport": request.GET.get("_export") in ("docx", "xlsx"),
            },
        )
        # Strona zależy od sesji — nie może trafić do cache'a pośredników.
        response["Cache-Control"] = "no-store"
        return response
