"""Klient Clarivate WoS Links AMR z bezpiecznym transportem.

Pakiet ``wosclient`` składa zapytanie XML i czyta odpowiedź, ale sam wysyła
je gołym ``requests.post``: bez limitu czasu (zawieszony serwer blokuje
worker Celery), bez limitu rozmiaru odpowiedzi i z parsowaniem XML bez
kontroli DTD. Tu zostawiamy z pakietu tylko składanie i czytanie XML,
a zapytanie idzie przez :mod:`bpp.util.bezpieczny_http`:

* tylko ``https:443`` na publiczny adres, przypięty DNS, bez proxy ze
  środowiska;
* limit czasu pojedynczej operacji i całego zapytania, limit rozmiaru;
* POST nie idzie za przekierowaniem, więc login i hasło (wysyłane w treści
  XML) nie trafią na serwer wskazany przez odpowiedź;
* odpowiedź z DTD lub deklaracją encji jest odrzucana przed parsowaniem.

Login i hasło są wstawiane do szablonu XML pakietu przez ``str.format`` —
escapujemy je, żeby znaki ``<``, ``&`` w haśle nie psuły zapytania.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

from wosclient import const as wos_const
from wosclient import wosclient as wos
from wosclient.exceptions import MultipleObjectsReturned, ParameterException
from wosclient.util import grouper

from bpp.util import bezpieczny_http

#: Limit czasu pojedynczej operacji sieciowej (sekundy).
TIMEOUT = 30

#: Całkowity budżet czasu na jedno zapytanie (paczka do 50 rekordów).
DEADLINE = 120

#: Limit rozmiaru odpowiedzi — paczka 50 rekordów to kilkadziesiąt kB.
MAX_BAJTOW = 2 * 1024 * 1024


def wyslij_zapytanie(xml: str) -> dict:
    """Wyślij zapytanie AMR i zwróć słownik ``{klucz_rekordu: {pole: wartość}}``.

    Błędy sieci i HTTP: wyjątki ``requests``. Niepoprawny XML albo XML
    z DTD: ``ValueError``."""
    resp = bezpieczny_http.post(
        wos_const.AMR_URL,
        data=xml.encode("utf-8"),
        headers={"Content-Type": "application/xml"},
        timeout=TIMEOUT,
        deadline=DEADLINE,
        max_bajtow=MAX_BAJTOW,
    )
    resp.raise_for_status()
    bezpieczny_http.odrzuc_dtd(resp.content)
    try:
        return wos.parse_reply(resp.content)
    except ET.ParseError as e:
        raise ValueError(f"Niepoprawny XML w odpowiedzi WoS AMR: {e}") from None


class BezpiecznyWoSClient:
    """Odpowiednik ``wosclient.wosclient.WoSClient`` z bezpiecznym transportem."""

    def __init__(self, username, password):
        self.username = username
        self.password = password

    def _zapytanie_xml(self, items):
        return wos.prepare_request(
            items, escape(self.username or ""), escape(self.password or "")
        )

    def query_single(self, pmid=None, doi=None):
        if pmid is None and doi is None:
            raise ParameterException("Please specify PubMedID or DOI or both")
        qdict = {}
        if pmid:
            qdict["pmid"] = pmid
        if doi:
            qdict["doi"] = doi
        ret = wyslij_zapytanie(self._zapytanie_xml([qdict]))
        if len(ret) > 1:
            raise MultipleObjectsReturned("More than one object returned")
        return ret["0"]

    def query_multiple(self, iterable):
        for group in grouper(iterable, wos_const.BATCH_SIZE):
            yield wyslij_zapytanie(self._zapytanie_xml(group))
