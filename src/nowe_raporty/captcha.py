"""Captcha (ALTCHA) przed raportem dla osób niezalogowanych — jako opcja.

Włącza ją poziom dostępu ``DefinicjaRaportu.DOSTEP_WSZYSCY_CAPTCHA``
(domyślny dla raportów publicznych). Mechanizm
ten sam co przy eksporcie publikacji autora (``bpp.views.eksport_autora``):
ALTCHA liczona w przeglądarce, weryfikowana na serwerze, bez usług firm
trzecich.

Weryfikacja jest wymagana ZA KAŻDYM RAZEM — każde wygenerowanie raportu
(także zmiana sortowania) i każdy eksport to nowe rozwiązanie:

1. GET niezalogowanego pokazuje — w miejscu raportu — stronę z weryfikacją,
2. POST z rozwiązaniem pod ten sam adres (z parametrami raportu) zwraca
   raport albo plik eksportu jako odpowiedź na TO żądanie.

Serwer niczego nie zapamiętuje w sesji: nie ma ciasteczka, które robot
mógłby rozwiązać raz i rozdać tysiącom adresów IP. Rozwiązanie jest
jednorazowe — użyte wyzwanie trafia do cache'u (``cache.add``, atomowo)
na czas jego ważności.
"""

import base64
import json
import logging

from django import forms
from django.conf import settings
from django.template.response import TemplateResponse
from django.urls import reverse_lazy
from django_altcha import AltchaField, get_cache, get_challenge_expire_seconds

from django_bpp.settings.altcha_key_guard import (
    altcha_klucz_niebezpieczny_placeholder,
)

logger = logging.getLogger(__name__)


def klucz_altcha_jest_placeholderem() -> bool:
    """Czy ``ALTCHA_HMAC_KEY`` to wartość jawnie znana (captcha do podrobienia)."""
    return altcha_klucz_niebezpieczny_placeholder(
        getattr(settings, "ALTCHA_HMAC_KEY", ""),
        unset_sentinel=getattr(settings, "ALTCHA_HMAC_KEY_UNSET", None),
    )


class JednorazowaAltchaField(AltchaField):
    """``AltchaField`` z atomowym oznaczaniem użytego wyzwania.

    django-altcha sprawdza użycie przez ``get`` i dopiero potem ``set`` —
    dwa równoległe żądania z tym samym rozwiązaniem mogłyby przejść oba.
    ``cache.add`` zapisuje tylko wtedy, gdy klucza nie ma (w Redisie jedna
    operacja), więc przechodzi dokładnie jedno. Klucz ten sam co
    w django-altcha: rozwiązania nie da się też użyć w innym formularzu.

    Uwaga: cache, który nic nie przechowuje (DummyCache w dev), nie daje
    tej ochrony — produkcja ma Redis.
    """

    def replay_attack_protection(self, payload):
        try:
            wyzwanie = json.loads(base64.b64decode(payload).decode())["challenge"]
        except (ValueError, KeyError, TypeError) as blad:
            logger.warning("ALTCHA: nie udało się odczytać rozwiązania: %s", blad)
            raise forms.ValidationError(
                self.error_messages["error"], code="error"
            ) from blad
        if not isinstance(wyzwanie, str) or not wyzwanie:
            raise forms.ValidationError(self.error_messages["error"], code="error")

        if not get_cache().add(
            key=wyzwanie, value=True, timeout=get_challenge_expire_seconds()
        ):
            logger.warning("ALTCHA: próba ponownego użycia rozwiązania")
            raise forms.ValidationError(self.error_messages["replay"], code="invalid")


class CaptchaRaportuForm(forms.Form):
    # `auto="onload"`: weryfikacja liczy się sama od wejścia na stronę,
    # użytkownik tylko klika „Pokaż raport”.
    captcha = JednorazowaAltchaField(
        label="Weryfikacja",
        challengeurl=reverse_lazy("nowe_raporty:captcha_wyzwanie"),
        auto="onload",
    )


class CaptchaDlaNiezalogowanychMixin:
    """Przed raportem pokaż niezalogowanemu weryfikację ALTCHA (gdy włączona).

    Wymaga ``self.definicja`` (``RaportDostepMixin``) i musi stać w MRO za nim
    — najpierw uprawnienia do raportu, potem captcha.
    """

    captcha_template_name = "nowe_raporty/captcha.html"

    def captcha_wymagana(self, request) -> bool:
        if request.user.is_authenticated:
            return False
        if self.definicja.poziom_dostepu != self.definicja.DOSTEP_WSZYSCY_CAPTCHA:
            return False
        # Bez prawdziwego klucza rozwiązanie da się podrobić bez liczenia:
        # weryfikacja byłaby pozorna, więc jej nie pokazujemy (raport działa
        # jak przy poziomie „bez weryfikacji”).
        return not klucz_altcha_jest_placeholderem()

    def dispatch(self, request, *args, **kwargs):
        if not self.captcha_wymagana(request):
            return super().dispatch(request, *args, **kwargs)

        if request.method != "POST":
            return self._strona_captchy(request, CaptchaRaportuForm())

        form = CaptchaRaportuForm(request.POST)
        if not form.is_valid():
            return self._strona_captchy(request, form)
        # Raport / eksport jako odpowiedź na ten POST — bez przekierowania
        # i bez śladu w sesji. Parametry raportu są w adresie (request.GET).
        response = self.get(request, *args, **kwargs)
        response["Cache-Control"] = "no-store"
        return response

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
        response["Cache-Control"] = "no-store"
        return response
