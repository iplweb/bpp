"""Token i widok potwierdzenia resetu hasła (GHSA-mg27-f6hp-rvm8).

``django-password-policies`` podpisuje w linku resetu wyłącznie kolumnę
``password`` i znacznik czasu — bez identyfikatora użytkownika. Konta
z identyczną wartością tej kolumny (np. pustą, jak konta zakładane kiedyś
przez logowanie Microsoft) miały więc identyczny podpis, a link z jednego
konta otwierał drugie po podmianie ``uid``.

BPP generuje i sprawdza token sam, przez ``PasswordResetTokenGenerator``
z Django: skrót obejmuje ``pk``, hash hasła, ``last_login`` i e-mail, więc
token jest związany z kontem i wygasa po zmianie hasła (link jednorazowy).
Format adresu (``uid/timestamp/signature``) zostaje bez zmian — token
``<ts_b36>-<hash>`` dzielimy na dwie części.
"""

from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.utils.decorators import method_decorator
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.views.decorators.cache import never_cache
from password_policies.views import PasswordResetConfirmView


class BppPasswordResetTokenGenerator(PasswordResetTokenGenerator):
    key_salt = "django_bpp.reset_hasla.BppPasswordResetTokenGenerator"


token_resetu = BppPasswordResetTokenGenerator()


def ma_haslo_lokalne(user):
    """Czy konto ma ustawione hasło BPP (a nie puste lub nieużywalne).

    ``has_usable_password()`` z Django uznaje pusty ciąg za hasło używalne,
    dlatego pusty ciąg sprawdzamy osobno.
    """
    return bool(user.password) and user.has_usable_password()


def parametry_linku(user):
    """Zwraca ``(uid, timestamp, signature)`` do ``password_reset_confirm``."""
    timestamp, signature = token_resetu.make_token(user).split("-", 1)
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    return uid, timestamp, signature


class BppPasswordResetConfirmView(PasswordResetConfirmView):
    """Weryfikuje link tokenem związanym z kontem (zamiast podpisu z pakietu)."""

    @method_decorator(never_cache)
    def dispatch(self, request, *args, **kwargs):
        self.uidb64, self.timestamp, self.signature = args[:3]
        self.user = None
        self.validlink = False

        User = get_user_model()
        try:
            uid = force_str(urlsafe_base64_decode(self.uidb64))
            self.user = User.objects.get(pk=uid)
        except (ValueError, TypeError, OverflowError, User.DoesNotExist):
            self.user = None

        if (
            self.user is not None
            and self.user.is_active
            and ma_haslo_lokalne(self.user)
            and token_resetu.check_token(
                self.user, f"{self.timestamp}-{self.signature}"
            )
        ):
            self.validlink = True
        else:
            # Szablon nie może zdradzać, czyje konto kryje się pod ``uid``.
            self.user = None

        # Pomijamy ``dispatch`` z ``password_policies`` (stary podpis),
        # zostawiając resztę łańcucha (``LoggedOutMixin``, ``FormView``).
        return super(PasswordResetConfirmView, self).dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        if not self.validlink:
            # Bez konta nie da się zbudować formularza (``form_class(None)``);
            # szablon i tak go nie pokazuje przy nieważnym linku.
            kwargs.setdefault("form", None)
        return super().get_context_data(**kwargs)
