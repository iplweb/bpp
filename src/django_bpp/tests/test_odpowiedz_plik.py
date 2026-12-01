"""Ciasteczko „serwer odpowiedział” (OdpowiedzPlikMiddleware)."""

import pytest
from django.http import HttpResponse, HttpResponseRedirect, StreamingHttpResponse
from django.test import Client, RequestFactory
from django.urls import reverse

from django_bpp.odpowiedz_plik import POLE, PREFIKS, OdpowiedzPlikMiddleware

TOKEN = "0123456789abcdef" * 2
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _plik(status=200):
    return HttpResponse(
        b"x",
        status=status,
        headers={"Content-Disposition": 'attachment; filename="a.xlsx"'},
    )


def _uruchom(request, odpowiedz, czytaj=True):
    def widok(request):
        if czytaj:
            request.POST  # noqa: B018 — jak CsrfViewMiddleware
        return odpowiedz

    return OdpowiedzPlikMiddleware(widok)(request)


def _post(token=TOKEN, **kw):
    return RequestFactory().post("/a/", {POLE: token}, **kw)


@pytest.mark.parametrize(
    "odpowiedz,wartosc",
    [
        (_plik(), "plik"),
        (StreamingHttpResponse([b"a"], content_type=XLSX), "plik"),
        (HttpResponse(status=204), "plik"),
        (_plik(status=500), "blad"),
        (HttpResponse("strona"), "strona"),
        (HttpResponse("błąd", status=500), "strona"),
        (HttpResponse("brak uprawnień", status=403), "strona"),
        (HttpResponseRedirect("https://example.com/x"), "strona"),
    ],
    ids=lambda o: o if isinstance(o, str) else f"{o.status_code}",
)
def test_wartosc_ciasteczka(odpowiedz, wartosc):
    res = _uruchom(_post(), odpowiedz)
    assert res.cookies[PREFIKS + TOKEN].value == wartosc


def test_atrybuty_ciasteczka(settings):
    settings.SESSION_COOKIE_SECURE = True
    c = _uruchom(_post(), _plik()).cookies[PREFIKS + TOKEN]
    assert c["path"] == "/"
    assert c["samesite"] == "Lax"
    assert c["secure"] is True
    assert not c["httponly"]
    assert 0 < c["max-age"] <= 60


@pytest.mark.parametrize(
    "token",
    ["", "abc", TOKEN + "0", TOKEN.upper(), TOKEN[:-1] + ";", TOKEN[:-1] + "\n"],
)
def test_smiec_ignorowany(token):
    assert not _uruchom(_post(token), _plik()).cookies


def test_bez_tokenu_i_get_bez_ciasteczka():
    assert not _uruchom(RequestFactory().post("/a/", {"x": 1}), _plik()).cookies
    assert not _uruchom(RequestFactory().get("/a/", {POLE: TOKEN}), _plik()).cookies


def test_nie_czyta_tresci_zadania_nieczytanego_przez_widok():
    """Webhook/API: treść należy do widoku, middleware jej nie rusza."""
    request = _post()
    res = _uruchom(request, _plik(), czytaj=False)
    assert not res.cookies
    assert "_post" not in request.__dict__
    assert not request._read_started
    assert TOKEN.encode() in request.body


def test_widok_czytajacy_strumien_dziala():
    przeczytane = []

    def widok(request):
        przeczytane.append(request.read())
        return HttpResponse("ok")

    OdpowiedzPlikMiddleware(widok)(_post())
    assert TOKEN.encode() in przeczytane[0]


@pytest.mark.parametrize(
    "location", ["./5/ż/?a=1&b=%C5%BC", "http://testserver/a/5/%C5%BC/?a=1&b=%C5%BC"]
)
def test_przekierowanie_liczy_sie_dopiero_odpowiedz_na_get(location):
    res = _uruchom(_post(), HttpResponseRedirect(location))
    dalej = res.cookies[PREFIKS + TOKEN].value
    assert dalej.startswith("dalej-")

    rf = RequestFactory()
    rf.cookies[PREFIKS + TOKEN] = dalej
    # Inne żądania z tym ciasteczkiem (inna karta, odpytywanie) nic nie znaczą.
    for adres in ("/a/5/%C5%BC/?a=2&b=%C5%BC", "/a/5/%C5%BC/", "/inny/"):
        assert not _uruchom(rf.get(adres), _plik()).cookies

    wynik = _uruchom(rf.get("/a/5/%C5%BC/?a=1&b=%C5%BC"), _plik())
    assert wynik.cookies[PREFIKS + TOKEN].value == "plik"


def test_lancuch_przekierowan():
    rf = RequestFactory()
    res = _uruchom(_post(), HttpResponseRedirect("/b/"))
    rf.cookies[PREFIKS + TOKEN] = res.cookies[PREFIKS + TOKEN].value
    res = _uruchom(rf.get("/b/"), HttpResponseRedirect("/c/"))
    rf.cookies[PREFIKS + TOKEN] = res.cookies[PREFIKS + TOKEN].value
    res = _uruchom(rf.get("/c/"), HttpResponse("x"))
    assert res.cookies[PREFIKS + TOKEN].value == "strona"


@pytest.mark.django_db
def test_podpiety_w_aplikacji_odpowiedz_bledu_csrf(admin_user):
    """Cały stos middleware: 403 z CSRF też niesie sygnał."""
    client = Client(enforce_csrf_checks=True)
    client.force_login(admin_user)
    client.cookies["csrftoken"] = "a" * 32
    res = client.post(
        reverse("admin:bpp_konferencja_changelist"),
        {POLE: TOKEN, "csrfmiddlewaretoken": "b" * 32},
    )
    assert res.status_code == 403
    assert res.cookies[PREFIKS + TOKEN].value == "strona"


@pytest.mark.django_db
def test_podpiety_w_aplikacji_wyjatek_widoku(admin_user, mocker):
    def wybuch(self, request, *args, **kwargs):
        assert request.POST[POLE] == TOKEN
        raise RuntimeError

    mocker.patch(
        "bpp.admin.konferencja.KonferencjaAdmin.get_changelist_instance", wybuch
    )
    client = Client(raise_request_exception=False)
    client.force_login(admin_user)
    res = client.post(reverse("admin:bpp_konferencja_changelist"), {POLE: TOKEN})
    assert res.status_code == 500
    assert res.cookies[PREFIKS + TOKEN].value == "strona"
