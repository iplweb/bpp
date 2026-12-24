from rest_framework.authentication import BasicAuthentication
from rest_framework.exceptions import AuthenticationFailed

from dwuskladnikowe.logika import ma_drugi_skladnik, wymagane_2fa


class BasicAuthenticationBez2FA(BasicAuthentication):
    """HTTP Basic, który nie wpuszcza kont z 2FA ani takich,
    od których administrator go wymaga.

    Basic nie ma jak przekazać drugiego składnika — samo hasło dawałoby
    pełny dostęp przez API z pominięciem 2FA."""

    def authenticate_credentials(self, userid, password, request=None):
        wynik = super().authenticate_credentials(userid, password, request)
        if ma_drugi_skladnik(wynik[0]):
            raise AuthenticationFailed(
                "Konto ma włączone logowanie dwuskładnikowe — API nie przyjmuje "
                "dla niego samego hasła. Użyj tokenu OAuth albo osobnego konta."
            )
        if wymagane_2fa(wynik[0]):
            raise AuthenticationFailed(
                "Administrator wymaga na tym koncie logowania dwuskładnikowego — "
                "API nie przyjmuje dla niego samego hasła. Użyj tokenu OAuth."
            )
        return wynik
