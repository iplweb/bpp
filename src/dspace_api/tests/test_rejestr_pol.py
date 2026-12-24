"""Lista pól z rejestru metadanych DSpace zapisana w bazie: pobierana przy
zmianie danych połączenia z DSpace w ustawieniach uczelni i przyciskiem
„Autoryzuj ponownie”, poza tym czytana z bazy."""

from unittest import mock

import pytest
import requests
from django.urls import reverse
from model_bakery import baker

from bpp.models import Uczelnia
from dspace_api.client import DSpaceAuthError
from dspace_api.models import Rejestr_Pol_DSpace

POBRANIE = "dspace_api.rejestr.DSpaceClient.fetch_metadata_fields"


@pytest.fixture
def fernet_key(settings):
    from cryptography.fernet import Fernet

    settings.DSPACE_CREDENTIALS_KEY = Fernet.generate_key().decode()


@pytest.fixture
def uczelnia_dspace(fernet_key):
    u = baker.make("bpp.Uczelnia")
    u.dspace_api_endpoint = "https://repo.example.org/server/api"
    u.dspace_api_username = "api@uczelnia.pl"
    u.dspace_api_password = "has" + "lo1"
    u.save()
    return u


def _url_zmiany(u):
    return reverse("admin:bpp_uczelnia_change", args=[u.pk])


def _url_autoryzacji(u):
    return reverse("admin:bpp_uczelnia_autoryzuj_dspace", args=[u.pk])


# --- Klient i pobieranie -----------------------------------------------------


@pytest.mark.django_db
def test_fetch_metadata_fields_zaloguj_loguje_przed_pobraniem(uczelnia_dspace):
    from dspace_api.client import DSpaceClient

    klient = DSpaceClient(uczelnia_dspace)
    kolejnosc = []
    with (
        mock.patch.object(
            klient, "authenticate", side_effect=lambda: kolejnosc.append("login")
        ),
        mock.patch.object(
            klient,
            "_pola_rejestru",
            side_effect=lambda: kolejnosc.append("rejestr") or {"dc.title"},
        ),
    ):
        assert klient.fetch_metadata_fields(zaloguj=True) == {"dc.title"}
    assert kolejnosc == ["login", "rejestr"]


@pytest.mark.django_db
def test_pobierz_rejestr_przy_odrzuconym_logowaniu_pobiera_publicznie(
    uczelnia_dspace,
):
    from dspace_api.rejestr import pobierz_rejestr

    def pobranie(timeout=4, zaloguj=False):
        if zaloguj:
            raise DSpaceAuthError("złe hasło")
        return {"dc.title"}

    with mock.patch(POBRANIE, side_effect=pobranie):
        rejestr, blad = pobierz_rejestr(uczelnia_dspace)
    assert isinstance(blad, DSpaceAuthError)
    assert rejestr.pola == ["dc.title"]


@pytest.mark.django_db
def test_pobierz_rejestr_pusty_nie_jest_zapisywany(uczelnia_dspace):
    from dspace_api.client import DSpaceApiError
    from dspace_api.rejestr import pobierz_rejestr

    with mock.patch(POBRANIE, return_value=set()):
        with pytest.raises(DSpaceApiError):
            pobierz_rejestr(uczelnia_dspace)
    assert not Rejestr_Pol_DSpace.objects.exists()


# --- Zapis formularza uczelni ----------------------------------------------


@pytest.mark.parametrize(
    "pole,wartosc",
    [
        ("dspace_api_endpoint", "https://repo2.example.org/server/api"),
        ("dspace_api_username", "inny@uczelnia.pl"),
        ("dspace_api_password", "now" + "e2"),
    ],
)
@pytest.mark.django_db
def test_zmiana_danych_polaczenia_pobiera_rejestr(
    uczelnia_dspace, admin_app, monkeypatch, pole, wartosc
):
    from bpp.util import ssrf

    monkeypatch.setattr(ssrf, "resolve_ips", lambda host: ["93.184.216.34"])
    form = admin_app.get(_url_zmiany(uczelnia_dspace)).forms["uczelnia_form"]
    form[pole] = wartosc
    with mock.patch(POBRANIE, return_value={"dc.title", "dc.type"}) as pobranie:
        res = form.submit()
    assert res.status_code == 302, res.text[:2000]
    pobranie.assert_called_once()
    assert pobranie.call_args.kwargs["zaloguj"] is True
    rejestr = Rejestr_Pol_DSpace.objects.get(uczelnia=uczelnia_dspace)
    assert rejestr.pola == ["dc.title", "dc.type"]
    tresc = res.follow().text
    assert "Zalogowano do DSpace, pobrano 2 pola" in tresc


@pytest.mark.django_db
def test_zmiana_danych_polaczenia_blad_dspace_to_ostrzezenie(
    uczelnia_dspace, admin_app
):
    form = admin_app.get(_url_zmiany(uczelnia_dspace)).forms["uczelnia_form"]
    form["dspace_api_username"] = "inny@uczelnia.pl"
    with mock.patch(POBRANIE, side_effect=requests.Timeout()):
        res = form.submit()
    assert res.status_code == 302, res.text[:2000]
    assert "Nie udało się pobrać rejestru pól z DSpace" in res.follow().text
    assert Uczelnia.objects.get(pk=uczelnia_dspace.pk).dspace_api_username == (
        "inny@uczelnia.pl"
    )


@pytest.mark.django_db
def test_zwykly_zapis_formularza_nie_odpytuje_dspace(uczelnia_dspace, admin_app):
    form = admin_app.get(_url_zmiany(uczelnia_dspace)).forms["uczelnia_form"]
    form["tytul_strony_glownej"] = "Inny tytuł"
    with mock.patch(POBRANIE) as pobranie:
        res = form.submit()
    assert res.status_code == 302, res.text[:2000]
    pobranie.assert_not_called()


# --- Przycisk „Autoryzuj ponownie” -----------------------------------------


@pytest.mark.django_db
def test_formularz_pokazuje_przycisk_i_stan_rejestru(uczelnia_dspace, admin_client):
    from django.utils import timezone

    Rejestr_Pol_DSpace.objects.create(
        uczelnia=uczelnia_dspace,
        adres_api=uczelnia_dspace.dspace_api_endpoint,
        pola=["dc.title", "dc.type"],
        pobrano=timezone.now(),
    )
    tresc = admin_client.get(_url_zmiany(uczelnia_dspace)).content.decode()
    assert "Autoryzuj ponownie" in tresc
    assert f'formaction="{_url_autoryzacji(uczelnia_dspace)}"' in tresc
    assert "2 pola." in tresc


@pytest.mark.django_db
def test_przycisk_loguje_i_odswieza_rejestr(uczelnia_dspace, admin_client):
    from django.utils import timezone

    Rejestr_Pol_DSpace.objects.create(
        uczelnia=uczelnia_dspace,
        adres_api=uczelnia_dspace.dspace_api_endpoint,
        pola=["dc.title"],
        pobrano=timezone.now(),
    )
    with mock.patch(POBRANIE, return_value={"dc.title", "local.nowe"}) as pobranie:
        res = admin_client.post(_url_autoryzacji(uczelnia_dspace))
    assert res.status_code == 302
    assert res["Location"] == _url_zmiany(uczelnia_dspace) + "#tab-dspace"
    assert pobranie.call_args.kwargs["zaloguj"] is True
    assert Rejestr_Pol_DSpace.objects.get(uczelnia=uczelnia_dspace).pola == [
        "dc.title",
        "local.nowe",
    ]
    tresc = admin_client.get(res["Location"]).content.decode()
    assert "Zalogowano do DSpace, pobrano 2 pola" in tresc


@pytest.mark.django_db
def test_przycisk_odrzucone_logowanie(uczelnia_dspace, admin_client):
    def pobranie(timeout=4, zaloguj=False):
        if zaloguj:
            raise DSpaceAuthError("złe hasło")
        return {"dc.title"}

    with mock.patch(POBRANIE, side_effect=pobranie):
        res = admin_client.post(_url_autoryzacji(uczelnia_dspace), follow=True)
    tresc = res.content.decode()
    assert "DSpace odrzucił logowanie" in tresc
    assert Rejestr_Pol_DSpace.objects.get(uczelnia=uczelnia_dspace).pola == ["dc.title"]


@pytest.mark.django_db
def test_przycisk_tylko_post(uczelnia_dspace, admin_client):
    with mock.patch(POBRANIE) as pobranie:
        assert admin_client.get(_url_autoryzacji(uczelnia_dspace)).status_code == 405
    pobranie.assert_not_called()


@pytest.mark.django_db
def test_przycisk_tylko_dla_superuzytkownika(
    uczelnia_dspace, client, django_user_model
):
    from django.contrib.auth.models import Permission

    user = django_user_model.objects.create_user(
        username="redaktor", password="x" + "y", is_staff=True
    )
    user.user_permissions.add(Permission.objects.get(codename="change_uczelnia"))
    client.force_login(user)
    with mock.patch(POBRANIE) as pobranie:
        res = client.post(_url_autoryzacji(uczelnia_dspace))
    assert res.status_code == 403
    pobranie.assert_not_called()


@pytest.mark.parametrize(
    "n,tekst",
    [(1, "1 pole"), (2, "2 pola"), (5, "5 pól"), (12, "12 pól"), (444, "444 pola")],
)
def test_liczba_pol(n, tekst):
    from dspace_api.rejestr import liczba_pol

    assert liczba_pol(n) == tekst
