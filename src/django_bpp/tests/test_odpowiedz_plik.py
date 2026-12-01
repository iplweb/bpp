"""Ciasteczko „strona zostaje” (OdpowiedzPlikMiddleware)."""

import pytest
from django.http import HttpResponse, HttpResponseRedirect, StreamingHttpResponse
from django.test import RequestFactory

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
    "odpowiedz",
    [
        HttpResponse("strona"),
        HttpResponse("błąd", status=500),
        HttpResponse("brak uprawnień", status=403),
        HttpResponseRedirect("/b/"),
    ],
    ids=lambda o: str(o.status_code),
)
def test_odpowiedz_zastepujaca_strone_bez_ciasteczka(odpowiedz):
    """Blokada ma zostać do zmiany strony, także gdy ta wczytuje się wolno."""
    assert not _uruchom(_post(), odpowiedz).cookies


def test_podpiety_w_aplikacji(settings):
    nazwa = "django_bpp.odpowiedz_plik.OdpowiedzPlikMiddleware"
    csrf = "django.middleware.csrf.CsrfViewMiddleware"
    # Na zewnątrz CSRF: ten parsuje formularz, zanim odpowiedź tu wróci.
    assert settings.MIDDLEWARE.index(nazwa) < settings.MIDDLEWARE.index(csrf)
