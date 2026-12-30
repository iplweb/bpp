import pytest
from django.urls import reverse

from ai_search.models import Rozmowa, UstawieniaAI


@pytest.fixture
def staff_client(client, django_user_model):
    u = django_user_model.objects.create_user(
        username="ed", password="x", is_staff=True, is_superuser=True
    )
    client.force_login(u)
    return client


@pytest.mark.django_db
def test_menu_item_shown_when_configured(staff_client, settings):
    settings.BPP_AI_SEARCH_ENABLED = True
    settings.BPP_AI_BACKEND = "anthropic"
    settings.BPP_AI_API_KEY = "test-anthropic-key"
    r = staff_client.get("/")
    body = r.content.decode()
    assert reverse("ai_search:index") in body
    # pełny tryb — bez dopisku konfiguracyjnego
    assert "(konfiguracja)" not in body


@pytest.mark.django_db
def test_menu_item_shown_with_hint_when_not_configured(staff_client, settings):
    # Zmiana zachowania: gdy AI nie jest skonfigurowane, pozycja NADAL jest
    # widoczna dla personelu (prowadzi do instrukcji), ale z dopiskiem.
    settings.BPP_AI_SEARCH_ENABLED = False
    r = staff_client.get("/")
    body = r.content.decode()
    assert reverse("ai_search:index") in body
    assert "(konfiguracja)" in body


@pytest.mark.django_db
def test_menu_item_hidden_for_non_editor(client, django_user_model, settings):
    settings.BPP_AI_SEARCH_ENABLED = True
    settings.BPP_AI_API_KEY = "test-anthropic-key"
    u = django_user_model.objects.create_user(username="zwykly", password="x")
    client.force_login(u)
    r = client.get("/")
    assert reverse("ai_search:index") not in r.content.decode()


WYSZUKIWANIE, CZAT = "ai_search:index", "ai_search:czat"


@pytest.mark.parametrize(
    "ustawienia,widoczne",
    [
        ({}, {WYSZUKIWANIE, CZAT}),
        ({"czat": False}, {WYSZUKIWANIE}),
        ({"wyszukiwanie": False}, {CZAT}),
        ({"czat": False, "wyszukiwanie": False}, set()),
        ({"tryb": "wylaczone"}, set()),
        ({"tryb": "wlasny", "klucz_api": "x", "czat": False}, {WYSZUKIWANIE}),
    ],
)
def test_uczelnia_ukrywa_funkcje_w_menu(staff_client, uczelnia, ustawienia, widoczne):
    UstawieniaAI.objects.create(uczelnia=uczelnia, **ustawienia)
    html = staff_client.get("/").content.decode()
    w_menu = {n for n in (WYSZUKIWANIE, CZAT) if f'href="{reverse(n)}"' in html}
    assert w_menu == widoczne


@pytest.mark.parametrize(
    "pole,wylaczona,druga",
    [("wyszukiwanie", WYSZUKIWANIE, CZAT), ("czat", CZAT, WYSZUKIWANIE)],
)
def test_wylaczona_funkcja_nie_dziala_pod_adresem(
    staff_client, uczelnia, pole, wylaczona, druga
):
    UstawieniaAI.objects.create(uczelnia=uczelnia, **{pole: False})
    assert staff_client.get(reverse(wylaczona)).status_code == 404
    r = staff_client.post(reverse(wylaczona), {"pytanie": "prace z 2024"})
    assert r.status_code == 404
    assert staff_client.get(reverse(druga)).status_code == 200


def test_wylaczony_czat_nie_przyjmuje_ocen(staff_client, uczelnia, django_user_model):
    UstawieniaAI.objects.create(uczelnia=uczelnia, czat=False)
    rozmowa = Rozmowa.objects.create(
        user=django_user_model.objects.get(username="ed"),
        uczelnia=uczelnia,
        tury=[{"rodzaj": "blad", "tekst": "", "pytanie": "", "tresc": ""}],
    )
    adres = reverse("ai_search:czat_ocena", args=[rozmowa.pk])
    assert staff_client.post(adres, {"nr": "0", "ocena": "1"}).status_code == 404


def test_wylaczenie_dotyczy_jednej_uczelni(uczelnia):
    from model_bakery import baker

    from ai_search import ustawienia

    UstawieniaAI.objects.create(uczelnia=uczelnia, czat=False)
    druga = baker.make("bpp.Uczelnia", skrot="U2", nazwa="Druga")
    assert not ustawienia.oblicz(uczelnia).czat
    assert ustawienia.oblicz(druga).czat


def test_przelaczniki_w_adminie_uczelni(staff_client, uczelnia):
    adres = reverse("admin:bpp_uczelnia_change", args=[uczelnia.pk])
    html = staff_client.get(adres).content.decode()
    for pole in ("wyszukiwanie", "czat"):
        assert f'name="ustawienia_ai-0-{pole}"' in html
