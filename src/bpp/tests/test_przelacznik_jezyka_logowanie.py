"""Przełącznik języka na stronie logowania z parametrem ``next``.

Odnośnik przełącznika zawiera wtedy ``next`` w ``next`` — blokada łańcuchów
przekierowań (``MaliciousRequestBlockingMiddleware``) odpowiadała na niego
pustym HTTP 444.
"""

from urllib.parse import quote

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
