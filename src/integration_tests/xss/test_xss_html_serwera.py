"""„Trujące” dane bez przeglądarki: HTML z serwera nie może zawierać ładunku
jako znaczników.

Klient Django pobiera strony z ``strony.py`` oraz listy (z wyszukiwaniem)
i formularze zatrutych obiektów dla każdego modelu zarejestrowanego
w adminie. Łapie ``|safe``, ``mark_safe``, ``autoescape off``,
``format_html(f"...")`` — także na stronach, których nie ma na liście
testów przeglądarkowych. Nie łapie wstawiania HTML-a przez JavaScript.
"""

import pytest
from django.contrib import admin
from django.urls import NoReverseMatch, reverse

from integration_tests.xss.ladunki import PREFIKS, SUROWE_ZNACZNIKI
from integration_tests.xss.strony import STRONY, parametry


def _sprawdz_odpowiedz(odpowiedz, opis):
    assert odpowiedz.status_code < 400 or odpowiedz.status_code in (403, 404), (
        f"{opis}: HTTP {odpowiedz.status_code}"
    )
    typ = odpowiedz.get("Content-Type", "")
    if "html" not in typ and "json" not in typ:
        return
    tekst = odpowiedz.content.decode("utf-8", errors="replace")
    znalezione = [z for z in SUROWE_ZNACZNIKI if z in tekst]
    assert not znalezione, f"{opis}: surowy ładunek w HTML-u: {znalezione}"


@pytest.fixture
def trujace_dane(trujace_dane_z_modulu):
    """Dane budowane raz na moduł (patrz ``xss/conftest.py``)."""
    return trujace_dane_z_modulu


@pytest.fixture
def klient(client, admin_user):
    client.force_login(admin_user)
    return client


@pytest.mark.parametrize("strona", parametry(STRONY, serwer=True))
def test_strona_html_serwera(db, client, admin_user, trujace_dane, request, strona):
    for nazwa in strona.fikstury:
        request.getfixturevalue(nazwa)
    if strona.rola == "admin":
        client.force_login(admin_user)
    url = strona.url(trujace_dane)
    _sprawdz_odpowiedz(client.get(url, follow=True), f"{strona.nazwa} ({url})")


def _modele_admina():
    return sorted(
        (
            (model._meta.app_label, model._meta.model_name)
            for model in admin.site._registry
        ),
    )


# Obiekty z ``trujace_dane`` do otwarcia w formularzu zmiany, wg modelu.
OBIEKTY = {
    ("bpp", "uczelnia"): "uczelnia",
    ("bpp", "jednostka"): "jednostka",
    ("bpp", "autor"): "autor",
    ("bpp", "zrodlo"): "zrodlo",
    ("bpp", "wydawca"): "wydawca",
    ("bpp", "dyscyplina_naukowa"): "dyscyplina",
    ("bpp", "konferencja"): "konferencja",
    ("bpp", "seria_wydawnicza"): "seria",
    ("bpp", "wydawnictwo_ciagle"): "ciagle",
    ("bpp", "wydawnictwo_zwarte"): "zwarte",
    ("taggit", "tag"): "tag",
}


@pytest.mark.parametrize(
    ("app_label", "model_name"),
    [pytest.param(a, m, id=f"{a}.{m}") for a, m in _modele_admina()],
)
def test_admin_html_serwera(db, klient, trujace_dane, app_label, model_name):
    try:
        lista = reverse(f"admin:{app_label}_{model_name}_changelist")
    except NoReverseMatch:
        pytest.skip("model bez listy w adminie")

    for url in (lista, lista + "?q=" + PREFIKS):
        _sprawdz_odpowiedz(klient.get(url), f"admin {app_label}.{model_name} {url}")

    atrybut = OBIEKTY.get((app_label, model_name))
    if atrybut is None:
        return
    pk = getattr(trujace_dane, atrybut).pk
    for akcja in ("change", "history", "delete"):
        url = reverse(f"admin:{app_label}_{model_name}_{akcja}", args=(pk,))
        _sprawdz_odpowiedz(klient.get(url), f"admin {app_label}.{model_name} {akcja}")
