from django.contrib.admin.forms import AdminAuthenticationForm


class WymaganyDrugiKrok(Exception):
    """Hasło do panelu jest poprawne, ale konto ma drugi składnik."""

    def __init__(self, user):
        super().__init__(user.pk)
        self.user = user


class LogowanieAdminaForm(AdminAuthenticationForm):
    def confirm_login_allowed(self, user):
        from dwuskladnikowe.logika import ma_drugi_skladnik

        super().confirm_login_allowed(user)
        if ma_drugi_skladnik(user):
            raise WymaganyDrugiKrok(user)
