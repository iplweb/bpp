"""Przełącznik języka i menu „zaloguj” na stronie logowania z ``next``.

Adres bieżącej strony wstawiony do odnośnika daje wtedy ``next`` w ``next``,
a na to blokada łańcuchów przekierowań (``MaliciousRequestBlockingMiddleware``)
odpowiadała pustym HTTP 444.
"""

from urllib.parse import parse_qs, quote, urlsplit

import pytest
from bs4 import BeautifulSoup
from django.conf import settings
from django.urls import reverse

CEL = "/zglos_publikacje/nowe_zgloszenie/"


def _adres_przelacznika(powrot):
    return f"{reverse('set_language')}?language=en&next={quote(powrot)}"


@pytest.mark.django_db
def test_przelacznik_na_stronie_logowania_zachowuje_next(client, uczelnia):
    logowanie = f"{reverse('login_form')}?next={CEL}"
    strona = BeautifulSoup(client.get(logowanie).content, "html.parser")
    odnosnik = strona.select_one("a.bpp-jezyk__przycisk")["href"]
    assert "%3Fnext%3D" in odnosnik

    odpowiedz = client.get(odnosnik)

    assert odpowiedz.status_code == 302
    assert odpowiedz["Location"] == logowanie
    assert odpowiedz.cookies[settings.LANGUAGE_COOKIE_NAME].value == "en"

    po_zmianie = client.get(odpowiedz["Location"])
    assert po_zmianie.status_code == 200
    strona = BeautifulSoup(po_zmianie.content, "html.parser")
    assert strona.html["lang"] == "en"
    assert strona.select_one('input[name="next"]')["value"] == CEL


@pytest.mark.django_db
@pytest.mark.parametrize(
    "powrot",
    [
        "https://zly.example.com/?next=/",
        "//zly.example.com/?next=/",
        "/\\zly.example.com/?next=/",
        "javascript:alert(1)//?next=/",
    ],
)
def test_przelacznik_z_zagniezdzonym_next_nie_wychodzi_poza_serwis(
    client, uczelnia, powrot
):
    odpowiedz = client.get(_adres_przelacznika(powrot))

    assert odpowiedz.status_code == 302
    assert odpowiedz["Location"] == "/"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "obcy", ["https://zly.example.com/", "//zly.example.com/", "/\\zly.example.com/"]
)
def test_obcy_adres_w_zagniezdzonym_next_nie_dziala_po_zalogowaniu(
    client, uczelnia, django_user_model, obcy
):
    haslo = "taj" + "ne1"
    django_user_model.objects.create_user("jan", password=haslo)

    odpowiedz = client.get(
        _adres_przelacznika(f"{reverse('login_form')}?next={quote(obcy)}")
    )
    assert odpowiedz.status_code == 302
    assert odpowiedz["Location"].startswith(f"{reverse('login_form')}?")

    odpowiedz = client.post(
        odpowiedz["Location"], {"username": "jan", "password": haslo, "next": obcy}
    )

    assert odpowiedz.status_code == 302
    assert "zly.example.com" not in odpowiedz["Location"]


# --- Odnośniki „zaloguj” w menu górnym -----------------------------------------


def _odnosniki_logowania(client, adres):
    """Odnośniki logowania z menu górnego: ``{ścieżka: parametr next}``."""
    odpowiedz = client.get(adres)
    assert odpowiedz.status_code == 200
    strona = BeautifulSoup(odpowiedz.content, "html.parser")
    odnosniki = {}
    for odnosnik in strona.select("#example-menu a[href*='?next=']"):
        adres = urlsplit(odnosnik["href"])
        odnosniki[adres.path] = parse_qs(adres.query)["next"]
    return odnosniki


@pytest.mark.django_db
def test_menu_na_stronie_logowania_przekazuje_dalej_next(client, uczelnia):
    # Cel z własnymi parametrami — kodowanie nie może ich zgubić.
    cel = "/bpp/autorzy/?litera=A&q=x"
    adres = f"{reverse('login_form')}?next={quote(cel)}"

    odnosniki = _odnosniki_logowania(client, adres)

    assert {reverse("login_form"), reverse("admin:login")} <= set(odnosniki)
    for sciezka, nexty in odnosniki.items():
        assert nexty == [cel]
        assert client.get(f"{sciezka}?next={quote(cel)}").status_code in (200, 302)


@pytest.mark.django_db
def test_menu_na_stronie_logowania_pomija_obcy_next(client, uczelnia):
    adres = f"{reverse('login_form')}?next={quote('https://zly.example.com/')}"

    odnosniki = _odnosniki_logowania(client, adres)

    assert odnosniki
    assert all(nexty == ["/"] for nexty in odnosniki.values())


@pytest.mark.django_db
def test_menu_poza_logowaniem_wraca_na_biezaca_strone(client, uczelnia):
    adres = "/bpp/autorzy/?litera=A"

    odnosniki = _odnosniki_logowania(client, adres)

    assert odnosniki
    assert all(nexty == [adres] for nexty in odnosniki.values())


@pytest.mark.django_db
def test_logowanie_z_menu_na_stronie_logowania_prowadzi_do_celu(
    client, uczelnia, django_user_model
):
    haslo = "taj" + "ne1"
    django_user_model.objects.create_user("jan", password=haslo)
    odnosniki = _odnosniki_logowania(client, f"{reverse('login_form')}?next={CEL}")
    [cel] = odnosniki[reverse("login_form")]

    odpowiedz = client.post(
        f"{reverse('login_form')}?next={quote(cel)}",
        {"username": "jan", "password": haslo, "next": cel},
    )

    assert odpowiedz.status_code == 302
    assert odpowiedz["Location"] == CEL
