"""Redakcja prac przez hostowany ``/mcp/auth``: narzędzie bpp-mcp → klient
w procesie → ``/api/v1/redakcja/`` → baza i historia zmian.

Pełny stos (bramka bearera, mostek tokenu, ``ApiReadOnlyForBearerMiddleware``
z zakresem ``write``, DRF). Narzędzia redakcji są w bpp-mcp od 0.5.0 —
z wcześniejszą wersją test się pomija.
"""

import json
from datetime import timedelta

import bpp_mcp.tools
import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from model_bakery import baker
from oauth2_provider.models import get_access_token_model, get_application_model
from reversion.models import Version

from bpp.models import Charakter_Formalny, Jezyk, Typ_KBN, Wydawnictwo_Ciagle
from mcp_server.aplikacja import build_application
from mcp_server.routing import RouterHttp
from mcp_server.tests.utils import uruchom, wywolaj, zbuduj_scope

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(
        not hasattr(bpp_mcp.tools, "utworz_prace"),
        reason="narzędzia redakcji są w bpp-mcp od 0.5.0",
    ),
]

HOST = "bpp.example.test"
ZASOB = f"http://{HOST}/mcp"
NAGLOWKI = {
    "content-type": "application/json",
    "accept": "application/json, text/event-stream",
}
INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "0"},
    },
}


async def _django(scope, receive, send):
    await send({"type": "http.response.start", "status": 404, "headers": []})
    await send({"type": "http.response.body", "body": b""})


def _token(scope):
    user = baker.make(get_user_model(), is_active=True, is_superuser=True)
    app = get_application_model().objects.create(
        name="Claude",
        client_type="public",
        authorization_grant_type="authorization-code",
    )
    get_access_token_model().objects.create(
        user=user,
        application=app,
        token="tok-redakcja",
        scope=scope,
        expires=timezone.now() + timedelta(hours=1),
        resource=[ZASOB],
    )
    return user


def _wywolaj_narzedzie(settings, nazwa, argumenty):
    settings.ALLOWED_HOSTS = [HOST]
    mcp_app, start = build_application()
    router = RouterHttp(mcp_app, _django, start)
    naglowki = dict(NAGLOWKI, authorization="Bearer tok-redakcja")
    wywolanie = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {"name": nazwa, "arguments": argumenty},
    }

    async def biegnij():
        wyniki = []
        for cialo in (INITIALIZE, wywolanie):
            scope = zbuduj_scope("/mcp/auth", host=HOST, naglowki=naglowki)
            wyniki.append(await wywolaj(router, scope, cialo))
        return wyniki

    (_, (status, _, tresc)) = uruchom(biegnij)
    assert status == 200, tresc
    wynik = json.loads(tresc)["result"]
    return wynik, wynik["content"][0]["text"]


@pytest.fixture
def dane(uczelnia, standard_data):
    uczelnia.api_v1_redakcja = True
    uczelnia.save()
    return {
        "tytul_oryginalny": "Praca wrzucona przez asystenta",
        "rok": 2025,
        "charakter_formalny": Charakter_Formalny.objects.get(skrot="AC").pk,
        "jezyk": Jezyk.objects.get(skrot="pol.").pk,
        "typ_kbn": Typ_KBN.objects.first().pk,
    }


def test_utworz_prace_podglad_i_zapis_przez_mcp(settings, dane):
    user = _token("read write")
    argumenty = {"typ": "wydawnictwo_ciagle", "dane": dane}

    wynik, tekst = _wywolaj_narzedzie(settings, "utworz_prace", argumenty)
    assert not wynik.get("isError"), tekst
    podglad = json.loads(tekst)
    assert podglad["podglad"] is True and podglad["token"]
    assert not Wydawnictwo_Ciagle.objects.exists()

    wynik, tekst = _wywolaj_narzedzie(
        settings,
        "utworz_prace",
        {**argumenty, "zatwierdz": True, "token": podglad["token"]},
    )
    assert not wynik.get("isError"), tekst
    assert json.loads(tekst)["zapisano"] is True

    rekord = Wydawnictwo_Ciagle.objects.get()
    rewizja = Version.objects.get_for_object(rekord).get().revision
    assert rewizja.user == user
    assert rewizja.zrodlo_zmiany.zrodlo == "api"
    assert rewizja.zrodlo_zmiany.aplikacja_nazwa == "Claude"


def test_token_tylko_do_odczytu_dostaje_czytelna_odmowe(settings, dane):
    _token("read")
    wynik, tekst = _wywolaj_narzedzie(
        settings, "utworz_prace", {"typ": "wydawnictwo_ciagle", "dane": dane}
    )
    assert wynik.get("isError")
    assert "zgody na zapis" in tekst
    assert not Wydawnictwo_Ciagle.objects.exists()


@pytest.mark.skipif(
    not hasattr(bpp_mcp.tools, "analizuj_pdf"),
    reason="analizuj_pdf jest w bpp-mcp od 0.5.0",
)
def test_analizuj_pdf_przez_mcp(settings, uczelnia):
    """PDF jako base64 → narzędzie → ``redakcja/pdf/`` → GROBID (atrapa)."""
    import base64
    from unittest.mock import patch

    from import_common.grobid import parsuj_tei
    from import_common.tests.grobid_tei_przyklad import PDF_BAJTY, TEI_ARTYKUL

    uczelnia.api_v1_redakcja = True
    uczelnia.save()
    settings.GROBID_URL = "http://grobid:8070"
    _token("read write")
    argumenty = {
        "plik_base64": base64.b64encode(PDF_BAJTY).decode(),
        "nazwa_pliku": "praca.pdf",
    }
    with patch(
        "api_v1.redakcja.pdf.metadane_z_pdf", return_value=parsuj_tei(TEI_ARTYKUL)
    ):
        wynik, tekst = _wywolaj_narzedzie(settings, "analizuj_pdf", argumenty)
    assert not wynik.get("isError"), tekst
    odpowiedz = json.loads(tekst)
    assert odpowiedz["dane"]["doi"] == "10.1234/TEST.2023.001"
    assert odpowiedz["autorzy"][0]["nazwisko"] == "Kowalski"
    assert "dopasowanie" in odpowiedz
