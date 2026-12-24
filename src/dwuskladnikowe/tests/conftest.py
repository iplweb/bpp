import pytest

from dwuskladnikowe import logika

LOGIN = "kmicic"
HASLO = "wrzos-kaktus-" + "lipa-7"


@pytest.fixture
def konto(django_user_model, uczelnia):
    return django_user_model.objects.create_user(
        username=LOGIN,
        password=HASLO,  # ggignore
    )


@pytest.fixture
def sekret():
    return logika.nowy_sekret()


@pytest.fixture
def konto_2fa(konto, sekret):
    logika.zapisz_aplikacje(konto, sekret, krok=0)
    return konto


@pytest.fixture
def kod(sekret):
    """Aktualny kod z „telefonu” (``przesuniecie`` w krokach po 30 s)."""
    import time

    def podaj(przesuniecie=0):
        return logika.kod_totp(sekret, int(time.time()) // 30 + przesuniecie)

    return podaj
