"""Pobieranie pliku skryptem (PobieranieMiddleware)."""

import pytest
from django.contrib import messages
from django.contrib.messages import get_messages
from django.http import HttpResponse, HttpResponseRedirect
from django.test import Client
from django.urls import path, reverse

from django_bpp import pobieranie, urls

POBIERANIE = {pobieranie.NAGLOWEK: "1"}
URL = "/__test-pobieranie__/"


class _Widok:
    zadania = []
    odpowiedz = None


def _widok(request):
    _Widok.zadania.append(request.method)
    return _Widok.odpowiedz(request)


urlpatterns = [path(URL.strip("/") + "/", _widok), *urls.urlpatterns]
pytestmark = pytest.mark.urls(__name__)


@pytest.fixture
def widok():
    """Podmieniany widok: ``widok.odpowiedz = lambda request: …``."""
    _Widok.zadania = []
    _Widok.odpowiedz = staticmethod(lambda r: HttpResponse("<h1>Zażółć</h1>"))
    return _Widok


@pytest.fixture
def url():
    return URL


@pytest.mark.django_db
def test_strona_po_post_widoczna_bez_powtorzenia(admin_client, url, widok):
    res = admin_client.post(url + "?q=ż", headers=POBIERANIE)
    assert res[pobieranie.NAGLOWEK_STRONA] == "1"

    po = admin_client.get(url + "?q=ż")
    assert po.content.decode() == "<h1>Zażółć</h1>"
    assert po["Content-Type"].startswith("text/html")
    assert widok.zadania == ["POST"]  # widok nie został wywołany drugi raz

    # Jednorazowo: odświeżenie pokazuje zwykłą stronę.
    admin_client.get(url + "?q=ż")
    assert widok.zadania == ["POST", "GET"]
    assert not admin_client.session.get(pobieranie.KLUCZ_SESJI)


@pytest.mark.django_db
def test_schowana_strona_tylko_pod_swoim_adresem(admin_client, url, widok):
    admin_client.post(url, headers=POBIERANIE)
    admin_client.get(url + "?q=inne")
    admin_client.get(url, headers={"X-Requested-With": "XMLHttpRequest"})
    assert widok.zadania == ["POST", "GET", "GET"]
    admin_client.get(url)
    assert widok.zadania == ["POST", "GET", "GET"]


@pytest.mark.django_db
def test_cudza_sesja_nie_widzi_strony(admin_client, admin_user, url, widok):
    admin_client.post(url, headers=POBIERANIE)
    inny = Client()
    inny.force_login(admin_user)
    inny.cookies[pobieranie.CIASTECZKO] = admin_client.cookies[
        pobieranie.CIASTECZKO
    ].value
    inny.get(url)
    assert widok.zadania == ["POST", "GET"]


@pytest.mark.django_db
def test_komunikat_po_przekierowaniu_nie_przepada(admin_client, url, widok):
    def odpowiedz(request):
        if request.method == "POST":
            messages.warning(request, "Eksport niedostępny")
            return HttpResponseRedirect(url)
        return HttpResponse("; ".join(str(m) for m in get_messages(request)))

    widok.odpowiedz = staticmethod(odpowiedz)
    # Przeglądarka przenosi nagłówek fetch na przekierowanie.
    admin_client.post(url, headers=POBIERANIE, follow=True)
    assert "Eksport niedostępny" in admin_client.get(url).content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize("wiek,widoczna", [(30, True), (90, False)])
def test_strona_wygasa(admin_client, url, widok, mocker, wiek, widoczna):
    import time

    teraz = time.time()
    mocker.patch("django_bpp.pobieranie.time.time", return_value=teraz - wiek)
    admin_client.post(url, headers=POBIERANIE)
    mocker.patch("django_bpp.pobieranie.time.time", return_value=teraz)
    admin_client.get(url)
    assert widok.zadania == (["POST"] if widoczna else ["POST", "GET"])


@pytest.mark.django_db
def test_sesja_nie_rosnie(admin_client, url, widok):
    for _ in range(6):
        admin_client.post(url, headers=POBIERANIE)
    assert len(admin_client.session[pobieranie.KLUCZ_SESJI]) == pobieranie.MAX_STRON


@pytest.mark.django_db
def test_za_duza_strona_nie_trafia_do_sesji(admin_client, url, widok, mocker):
    mocker.patch("django_bpp.pobieranie.MAX_ROZMIAR", 5)
    res = admin_client.post(url, headers=POBIERANIE)
    assert pobieranie.NAGLOWEK_STRONA not in res
    assert pobieranie.KLUCZ_SESJI not in admin_client.session


@pytest.mark.django_db
def test_plik_i_blad_bez_zmian(admin_client, url, widok):
    naglowki = {"Content-Disposition": 'attachment; filename="a.bib"'}
    widok.odpowiedz = lambda r: HttpResponse("x", headers=naglowki)
    res = admin_client.post(url, headers=POBIERANIE)
    assert res.content == b"x"
    widok.odpowiedz = lambda r: HttpResponse("błąd", status=500)
    assert admin_client.post(url, headers=POBIERANIE).status_code == 500
    assert pobieranie.KLUCZ_SESJI not in admin_client.session


@pytest.mark.django_db
def test_wygasla_sesja_401_zamiast_strony_logowania(client):
    url = reverse("admin:bpp_konferencja_changelist")
    assert client.post(url).status_code == 302
    assert client.post(url, headers=POBIERANIE).status_code == 401


@pytest.mark.django_db
def test_zwykle_zadania_bez_zmian(admin_client, url, widok):
    res = admin_client.post(url)
    assert pobieranie.NAGLOWEK_STRONA not in res
    assert pobieranie.CIASTECZKO not in res.cookies
    assert pobieranie.KLUCZ_SESJI not in admin_client.session


@pytest.mark.django_db
def test_lista_oznacza_akcje_zwracajace_plik(admin_client):
    res = admin_client.get(reverse("admin:bpp_wydawnictwo_zwarte_changelist"))
    assert (
        'data-akcje-plik="export_selected_bibtex export_selected_xlsx"'
        in res.content.decode()
    )
