from crispy_forms.helper import FormHelper
from crispy_forms_foundation.layout import (
    HTML,
    ButtonHolder,
    Column,
    Fieldset,
    Layout,
    Row,
    Submit,
)
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import translation
from django.utils.translation import gettext_lazy
from password_policies.forms import (
    PasswordPoliciesChangeForm,
    PasswordPoliciesForm,
    PasswordResetForm,
)


class BppSetPasswordForm(PasswordPoliciesForm):
    """Set a new password after following a reset link.

    Marks both fields as ``new-password`` so password managers (Bitwarden
    etc.) offer a generated password and update the saved login.
    """

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        for name in ("new_password1", "new_password2"):
            self.fields[name].widget.attrs["autocomplete"] = "new-password"


class BppPasswordChangeForm(PasswordPoliciesChangeForm):
    AUTOCOMPLETE = {
        "old_password": "current-password",
        "new_password1": "new-password",
        "new_password2": "new-password",
    }

    def __init__(self, *args, **kw):
        self.helper = FormHelper()
        self.helper.form_method = "post"
        self.helper.layout = Layout(
            Fieldset(
                gettext_lazy("Zmień hasło"),
                # Hidden username lets password managers (Bitwarden etc.) tell
                # which saved login the new password belongs to.
                HTML(
                    '<input type="text" name="username" autocomplete="username"'
                    ' value="{{ form.user.get_username }}" hidden>'
                ),
                Row(Column("old_password")),
                Row(Column("new_password1")),
                Row(Column("new_password2")),
            ),
            ButtonHolder(
                Submit("submit", gettext_lazy("Zmień hasło"), css_class="button white")
            ),
        )

        super().__init__(*args, **kw)
        # Without autocomplete hints password managers do not recognise this
        # as a "change password" form and offer no generated password.
        for name, hint in self.AUTOCOMPLETE.items():
            self.fields[name].widget.attrs["autocomplete"] = hint
        self.fields["new_password1"].help_text = gettext_lazy(
            "Co najmniej %(liczba)s znaków. Nie musi "
            "zawierać cyfr ani znaków specjalnych — najłatwiej zapamiętać "
            "kilka słów, np. całe zdanie. Unikaj imion, nazwisk, nazw "
            "miejscowości i dat z dopisanymi cyframi."
        ) % {"liczba": settings.PASSWORD_MIN_LENGTH}


class BppPasswordResetForm(PasswordResetForm):
    """Formularz resetu hasła, który NIE informuje, czy konto istnieje.

    Bazowy formularz ``password_policies`` zgłasza błąd walidacji dla adresu
    bez konta (lub z kontem bez używalnego hasła). Tutaj każdy poprawny
    składniowo adres przechodzi walidację; wiadomość dostają wyłącznie aktywne
    konta z używalnym hasłem, a pozostałe przypadki kończą się tą samą
    odpowiedzią — zachowanie zgodne z ``django.contrib.auth``.

    Konta bez hasła lokalnego (puste lub nieużywalne — np. logowane przez
    Microsoft/OIDC) nie dostają linku resetu, a sam link niesie token
    związany z kontem (``django_bpp.reset_hasla``, GHSA-mg27-f6hp-rvm8).
    """

    def clean_email(self):
        from django_bpp.reset_hasla import ma_haslo_lokalne

        email = self.cleaned_data["email"]
        self.users_cache = [
            user
            for user in get_user_model().objects.filter(
                email__iexact=email, is_active=True
            )
            if ma_haslo_lokalne(user)
        ]
        return email

    def save(
        self,
        domain_override=None,
        subject_template_name="registration/password_reset_subject.txt",
        email_template_name="registration/password_reset_email.txt",
        email_html_template_name="registration/password_reset_email.html",
        use_https=False,
        from_email=None,
        request=None,
    ):
        """Jak ``PasswordResetForm.save`` z ``password_policies``, ale mail
        idzie od nadawcy i przez serwer SMTP uczelni z adresu strony (FD#672).

        Wysyłka w ``django_bpp.reset_hasla.wyslij_maile_resetu`` (token nie
        trafia do argumentów zadań Celery). Token linku NIE pochodzi z pakietu (jego podpis nie
        wiąże się z kontem), tylko z ``django_bpp.reset_hasla``.
        """
        from bpp.models import Uczelnia
        from bpp.poczta import nadawca
        from django_bpp.reset_hasla import adres_strony_dla_linku, wyslij_maile_resetu

        uczelnia = Uczelnia.objects.get_for_request(request)
        from_email = from_email or nadawca(uczelnia)

        if domain_override:
            context = self.get_context_data(request, domain_override, use_https)
        else:
            # Nie ``get_current_site`` (``SITE_ID``) — adres, z którego
            # przyszło żądanie, o ile jest publiczną nazwą instalacji.
            domain, site_name = adres_strony_dla_linku(request)
            context = {
                "domain": domain,
                "site_name": site_name,
                "protocol": "https" if use_https else "http",
            }

        # Mail w języku strony, z której wysłano formularz; w workerze Celery
        # aktywny jest język domyślny, więc język jedzie w kontekście.
        context["jezyk"] = translation.get_language() or settings.LANGUAGE_CODE

        wyslij_maile_resetu(
            self.users_cache,
            uczelnia,
            context,
            {
                "subject_template_name": subject_template_name,
                "email_template_name": email_template_name,
                "email_html_template_name": email_html_template_name,
            },
            from_email,
        )
