"""Przejście zalogowanego użytkownika na inną uczelnię (inną domenę)."""

from urllib.parse import parse_qs, urlsplit

import pytest
from django.contrib.auth import BACKEND_SESSION_KEY, SESSION_KEY
from django.core import signing
from django.test import Client
from django.urls import reverse
from model_bakery import baker

from bpp import przejscie_miedzy_uczelniami as przejscie
from bpp.models import BppUser, Uczelnia

HASLO = "Przej" + "scie-1234!"
ORCID = "orcid_integration.backends.OrcidAuthenticationBackend"


@pytest.fixture(autouse=True)
def _dowolne_domeny(settings):
    settings.ALLOWED_HOSTS = ["*"]


@pytest.fixture
def redaktor(uczelnia1, uczelnia2):
    """Staff z dostępem do obu uczelni."""
    user = _konto("redaktor_obu", is_staff=True)
    user.accessible_uczelnie.add(uczelnia1, uczelnia2)
    return user


def _konto(nazwa, **pola):
    user = baker.make(BppUser, username=nazwa, is_active=True, **pola)
    user.set_password(HASLO)
    user.save()
    return user


def _zalogowany_klient(user, site):
    client = Client(HTTP_HOST=site.domain)
    client.force_login(user, backend=przejscie.DOMYSLNY_BACKEND)
    return client


def _wystaw(client, uczelnia, next_="/rok/2020/"):
    return client.post(
        reverse("przejdz_na_uczelnie", args=[uczelnia.pk]), {"next": next_}
    )


def _token_z(response):
    return parse_qs(urlsplit(response["Location"]).query)[przejscie.PARAMETR_TOKENU][
        0
    ]


@pytest.mark.django_db
def test_pelne_przejscie_loguje_na_drugiej_domenie(redaktor, site1, site2, uczelnia2):
    a = _zalogowany_klient(redaktor, site1)

    res = _wystaw(a, uczelnia2)

    assert res.status_code == 302
    cel = urlsplit(res["Location"])
    assert cel.netloc == site2.domain
    assert cel.path == reverse("przejscie_z_uczelni")
    assert res["Referrer-Policy"] == "no-referrer"

    b = Client(HTTP_HOST=site2.domain)
    res = b.get(f"{cel.path}?{cel.query}")

    assert res.status_code == 302
    assert res["Location"] == "/rok/2020/"
    assert res["Referrer-Policy"] == "no-referrer"
    assert int(b.session[SESSION_KEY]) == redaktor.pk
    assert b.session[BACKEND_SESSION_KEY] == przejscie.DOMYSLNY_BACKEND


@pytest.mark.django_db
def test_token_jednorazowy(redaktor, site1, site2, uczelnia2):
    a = _zalogowany_klient(redaktor, site1)
    url = _wystaw(a, uczelnia2)["Location"]
    sciezka = urlsplit(url)
    adres = f"{sciezka.path}?{sciezka.query}"

    assert SESSION_KEY in _klient_po(site2, adres).session
    drugi = _klient_po(site2, adres)
    assert SESSION_KEY not in drugi.session


def _klient_po(site, adres):
    client = Client(HTTP_HOST=site.domain)
    client.get(adres)
    return client


@pytest.mark.django_db
def test_ponowne_uzycie_przekierowuje_na_logowanie(redaktor, site1, site2, uczelnia2):
    a = _zalogowany_klient(redaktor, site1)
    token = _token_z(_wystaw(a, uczelnia2))
    adres = reverse("przejscie_z_uczelni") + f"?t={token}"
    Client(HTTP_HOST=site2.domain).get(adres)

    res = Client(HTTP_HOST=site2.domain).get(adres)

    assert res.status_code == 302
    assert res["Location"] == reverse("login_form")


@pytest.mark.django_db
def test_token_wygasly(redaktor, site1, site2, uczelnia2, monkeypatch):
    a = _zalogowany_klient(redaktor, site1)
    token = _token_z(_wystaw(a, uczelnia2))
    monkeypatch.setattr(przejscie, "CZAS_WAZNOSCI", -1)

    b = Client(HTTP_HOST=site2.domain)
    b.get(reverse("przejscie_z_uczelni") + f"?t={token}")

    assert SESSION_KEY not in b.session


@pytest.mark.django_db
def test_token_na_innym_site_odrzucony(redaktor, site1, site2, uczelnia2):
    """Token wystawiony dla B nie zaloguje na A (ani na żadnej innej domenie)."""
    a = _zalogowany_klient(redaktor, site1)
    token = _token_z(_wystaw(a, uczelnia2))

    inny = Client(HTTP_HOST=site1.domain)
    inny.get(reverse("przejscie_z_uczelni") + f"?t={token}")

    assert SESSION_KEY not in inny.session


@pytest.mark.django_db
def test_podrobiony_token_odrzucony(redaktor, site2, uczelnia2):
    token = signing.dumps({"u": redaktor.pk, "s": site2.pk}, salt="inny-salt")

    b = Client(HTTP_HOST=site2.domain)
    b.get(reverse("przejscie_z_uczelni") + f"?t={token}")

    assert SESSION_KEY not in b.session


@pytest.mark.django_db
def test_konto_dezaktywowane_po_wystawieniu(redaktor, site1, site2, uczelnia2):
    a = _zalogowany_klient(redaktor, site1)
    token = _token_z(_wystaw(a, uczelnia2))
    BppUser.objects.filter(pk=redaktor.pk).update(is_active=False)

    b = Client(HTTP_HOST=site2.domain)
    b.get(reverse("przejscie_z_uczelni") + f"?t={token}")

    assert SESSION_KEY not in b.session


@pytest.mark.django_db
def test_zmiana_hasla_uniewaznia_token(redaktor, site1, site2, uczelnia2):
    a = _zalogowany_klient(redaktor, site1)
    token = _token_z(_wystaw(a, uczelnia2))
    redaktor.set_password(HASLO[::-1])  # inne niż poprzednie
    redaktor.save()

    b = Client(HTTP_HOST=site2.domain)
    b.get(reverse("przejscie_z_uczelni") + f"?t={token}")

    assert SESSION_KEY not in b.session


@pytest.mark.django_db
def test_odebrany_dostep_po_wystawieniu(redaktor, site1, site2, uczelnia1, uczelnia2):
    a = _zalogowany_klient(redaktor, site1)
    token = _token_z(_wystaw(a, uczelnia2))
    redaktor.accessible_uczelnie.remove(uczelnia2)

    b = Client(HTTP_HOST=site2.domain)
    b.get(reverse("przejscie_z_uczelni") + f"?t={token}")

    assert SESSION_KEY not in b.session


@pytest.mark.django_db
def test_brak_dostepu_do_uczelni_docelowej(staff_user_uczelnia1, site1, uczelnia2):
    staff_user_uczelnia1.set_password(HASLO)
    staff_user_uczelnia1.save()
    a = _zalogowany_klient(staff_user_uczelnia1, site1)

    res = _wystaw(a, uczelnia2)

    assert res.status_code == 302
    assert urlsplit(res["Location"]).netloc == ""
    assert res["Location"] == "/rok/2020/"


@pytest.mark.django_db
def test_zwykle_konto_nie_przechodzi(site1, uczelnia1, uczelnia2):
    user = _konto("autor")
    a = _zalogowany_klient(user, site1)

    res = _wystaw(a, uczelnia2)

    assert przejscie.PARAMETR_TOKENU + "=" not in res["Location"]


@pytest.mark.django_db
def test_get_na_domenie_zrodlowej_odrzucony(redaktor, site1, uczelnia2):
    a = _zalogowany_klient(redaktor, site1)

    res = a.get(reverse("przejdz_na_uczelnie", args=[uczelnia2.pk]))

    assert res.status_code == 405


@pytest.mark.django_db
def test_niezalogowany_nie_dostaje_tokenu(site1, uczelnia2):
    res = Client(HTTP_HOST=site1.domain).post(
        reverse("przejdz_na_uczelnie", args=[uczelnia2.pk])
    )

    assert res.status_code == 302
    assert urlsplit(res["Location"]).netloc == ""
    assert urlsplit(res["Location"]).path == reverse("login_form")


@pytest.mark.django_db
def test_sesja_loginas_blokuje_przejscie(redaktor, site1, uczelnia2):
    from loginas import settings as la_settings

    a = _zalogowany_klient(redaktor, site1)
    sesja = a.session
    sesja[la_settings.USER_SESSION_FLAG] = "1"
    sesja.save()

    res = _wystaw(a, uczelnia2)

    assert przejscie.PARAMETR_TOKENU + "=" not in res["Location"]


@pytest.mark.parametrize(
    "sciezka,oczekiwana",
    [
        ("/rok/2020/?a=1", "/rok/2020/?a=1"),
        ("https://evil.example.org/", "/"),
        ("//evil.example.org/", "/"),
        ("/\\evil.example.org/", "/"),
        ("javascript:alert(1)", "/"),
        ("/a\r\nLocation: x", "/"),
        ("", "/"),
        (None, "/"),
    ],
)
def test_bezpieczna_sciezka(sciezka, oczekiwana):
    assert przejscie.bezpieczna_sciezka(sciezka) == oczekiwana


@pytest.mark.django_db
def test_obcy_next_nie_wychodzi_poza_domene(redaktor, site1, site2, uczelnia2):
    a = _zalogowany_klient(redaktor, site1)
    token = _token_z(_wystaw(a, uczelnia2, next_="//evil.example.org/"))

    res = Client(HTTP_HOST=site2.domain).get(
        reverse("przejscie_z_uczelni") + f"?t={token}"
    )

    assert res["Location"] == "/"


def _token_z_backendem(user, site, uczelnia, backend):
    a = _zalogowany_klient(user, site)
    sesja = a.session
    sesja[BACKEND_SESSION_KEY] = backend
    sesja.save()
    return _token_z(_wystaw(a, uczelnia))


@pytest.mark.django_db
def test_backend_zachowany(redaktor, site1, site2, uczelnia2):
    """Konto z logowania zewnętrznego (tu ORCID) zostaje na B przy tym samym
    backendzie — np. bez wymuszania polityki haseł."""
    token = _token_z_backendem(redaktor, site1, uczelnia2, ORCID)

    b = Client(HTTP_HOST=site2.domain)
    b.get(reverse("przejscie_z_uczelni") + f"?t={token}")

    assert b.session[BACKEND_SESSION_KEY] == ORCID


@pytest.mark.django_db
def test_nieznany_backend_zastapiony_domyslnym(
    redaktor, site1, site2, uczelnia2, settings
):
    token = _token_z_backendem(redaktor, site1, uczelnia2, ORCID)
    settings.AUTHENTICATION_BACKENDS = [przejscie.DOMYSLNY_BACKEND]

    b = Client(HTTP_HOST=site2.domain)
    b.get(reverse("przejscie_z_uczelni") + f"?t={token}")

    assert b.session[BACKEND_SESSION_KEY] == przejscie.DOMYSLNY_BACKEND


# --- Kto może przejść gdzie ---


@pytest.mark.django_db
def test_lista_superuser_wszystkie_poza_biezaca(
    superuser_multisite, uczelnia1, uczelnia2
):
    assert przejscie.uczelnie_do_przejscia(superuser_multisite, uczelnia1) == [
        uczelnia2
    ]


@pytest.mark.django_db
def test_lista_staff_tylko_przypisane(uczelnia1, uczelnia2, site1):
    trzecia = baker.make(Uczelnia, skrot="U3", nazwa="Uczelnia Trzecia")
    user = baker.make(BppUser, is_staff=True, is_active=True)
    user.accessible_uczelnie.add(uczelnia1, trzecia)

    assert przejscie.uczelnie_do_przejscia(user, uczelnia1) == [trzecia]


@pytest.mark.django_db
def test_lista_staff_bez_przypisanych_uczelni_wszystkie(uczelnia1, uczelnia2):
    user = baker.make(BppUser, is_staff=True, is_active=True)

    assert przejscie.uczelnie_do_przejscia(user, uczelnia1) == [uczelnia2]


@pytest.mark.django_db
def test_lista_pusta_dla_zwyklego_i_nieaktywnego(uczelnia1, uczelnia2):
    zwykly = baker.make(BppUser, is_staff=False, is_active=True)
    nieaktywny = baker.make(BppUser, is_staff=True, is_active=False)

    assert przejscie.uczelnie_do_przejscia(zwykly, uczelnia1) == []
    assert przejscie.uczelnie_do_przejscia(nieaktywny, uczelnia1) == []


@pytest.mark.django_db
def test_lista_pomija_uczelnie_w_koszu(superuser_multisite, uczelnia1, uczelnia2):
    uczelnia2.delete()

    assert przejscie.uczelnie_do_przejscia(superuser_multisite, uczelnia1) == []


# --- Menu ---


@pytest.mark.django_db
def test_menu_pokazuje_przejscie_w_instalacji_wielouczelnianej(
    redaktor, site1, uczelnia1, uczelnia2
):
    a = _zalogowany_klient(redaktor, site1)

    tresc = a.get("/").content.decode()

    assert f"przejdź na {uczelnia2.skrot}" in tresc
    assert f"przejdź na {uczelnia1.skrot}" not in tresc
    assert reverse("przejdz_na_uczelnie", args=[uczelnia2.pk]) in tresc


@pytest.mark.django_db
def test_menu_admina_pokazuje_przejscie(redaktor, site1, uczelnia1, uczelnia2):
    a = _zalogowany_klient(redaktor, site1)

    tresc = a.get(reverse("admin:index")).content.decode()

    assert f"🏛️ przejdź na {uczelnia2.skrot}" in tresc
    assert reverse("przejdz_na_uczelnie", args=[uczelnia2.pk]) in tresc


@pytest.mark.django_db
def test_menu_bez_przejscia_przy_jednej_uczelni(admin_client, uczelnia):
    tresc = admin_client.get("/").content.decode()

    assert "przejdź na" not in tresc
    assert "przejscie-miedzy-uczelniami.js" not in tresc
