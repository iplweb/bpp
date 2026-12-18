import json as complexjson
import time
import zlib

from crossref.restful import Works, build_url_endpoint
from requests.exceptions import HTTPError
from requests.exceptions import JSONDecodeError as RequestsJSONDecodeError
from requests.utils import guess_json_utf

from bpp.util import bezpieczny_http
from import_common.normalization import NiepoprawnyDOI, doi_do_zapytania

#: Limit rozmiaru treści po (ewentualnym) dodatkowym rozpakowaniu gzip.
MAX_ROZPAKOWANE = bezpieczny_http.MAX_BAJTOW

#: Najdłuższa przerwa między zapytaniami, jaką przyjmiemy z nagłówków
#: ``X-Rate-Limit-*`` CrossRef (biblioteka spała tyle, ile kazał serwer).
MAX_PRZERWA = 1.0


def _rozpakuj_gzip_z_limitem(dane: bytes) -> bytes:
    """Rozpakuj gzip, przerywając po ``MAX_ROZPAKOWANE`` bajtach (bomba)."""
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    wynik = d.decompress(dane, MAX_ROZPAKOWANE + 1)
    if len(wynik) > MAX_ROZPAKOWANE or d.unconsumed_tail:
        raise ValueError("Rozpakowana odpowiedź CrossRef jest za duża.")
    return wynik


def _rekord_pracy(odpowiedz, doi) -> bool:
    """Czy odpowiedź CrossRef to rekord pracy o tym DOI.

    DOI ze źródła może mieć dodatkowe segmenty (``10.1234/abc/agency``,
    ``…/transform/…``), które trafiają w inny zasób API — jego odpowiedź
    nie może zostać zapisana w ``CrossrefAPICache`` jako rekord pracy.
    Rekord pracy ma pole ``type``; DOI aliasu może się różnić od pytanego,
    więc samo porównanie DOI nie wystarcza i nie jest wymagane.
    """
    if not isinstance(odpowiedz, dict):
        return False
    message = odpowiedz.get("message")
    if not isinstance(message, dict):
        return False
    zwrocony = message.get("DOI")
    if not isinstance(zwrocony, str):
        return False
    return zwrocony.lower() == doi.lower() or isinstance(message.get("type"), str)


class PatchedWorks(Works):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Każde zapytanie biblioteki idzie przez bezpieczny klient (https/443,
        # publiczny IPv4, bez proxy, limit rozmiaru i czasu), a przerwę
        # dyktowaną przez nagłówki serwera ograniczamy.
        self.do_http_request = self._bezpieczne_zapytanie

    def _bezpieczne_zapytanie(  # noqa: PLR0913
        self,
        method,
        endpoint,
        data=None,
        files=None,
        timeout=100,
        only_headers=False,
        custom_header=None,
    ):
        headers = custom_header or self.custom_header
        # Liczba albo krotka (połączenie, odczyt); budżet całkowity i tak
        # przycina ją bezpieczny klient.
        limit = timeout or bezpieczny_http.TIMEOUT
        if only_headers is True:
            return bezpieczny_http.zapytanie(
                "HEAD", endpoint, headers=headers, timeout=limit
            )
        if method == "post":
            wynik = bezpieczny_http.post(
                endpoint, data=data, files=files, headers=headers, timeout=limit
            )
        else:
            wynik = bezpieczny_http.get(
                endpoint, params=data, headers=headers, timeout=limit
            )
        if self.throttle:
            self.http_request._update_rate_limits(wynik.headers)
            try:
                przerwa = self.http_request.throttling_time
            except (ZeroDivisionError, TypeError):
                przerwa = MAX_PRZERWA
            time.sleep(min(max(przerwa, 0.0), MAX_PRZERWA))
        return wynik

    # To jest zabrane z Requests
    def json(self, content, encoding, **kwargs):
        r"""Returns the json-encoded content of a response, if any.

        :param \*\*kwargs: Optional arguments that ``json.loads`` takes.
        :raises requests.exceptions.JSONDecodeError: If the response body does not
            contain valid json.
        """

        if not encoding and content and len(content) > 3:
            # No encoding set. JSON RFC 4627 section 3 states we should expect
            # UTF-8, -16 or -32. Detect which one to use; If the detection or
            # decoding fails, fall back to `self.text` (using charset_normalizer to make
            # a best guess).
            encoding = guess_json_utf(content)
            if encoding is not None:
                try:
                    return complexjson.loads(content.decode(encoding), **kwargs)
                except UnicodeDecodeError:
                    # Wrong UTF codec detected; usually because it's not UTF-8
                    # but some other 8-bit codec.  This is an RFC violation,
                    # and the server didn't bother to tell us what codec *was*
                    # used.
                    pass
                except RequestsJSONDecodeError as e:
                    raise RequestsJSONDecodeError(e.msg, e.doc, e.pos) from e

        try:
            return complexjson.loads(content, **kwargs)
        except RequestsJSONDecodeError as e:
            # Catch JSON-related errors and raise as requests.JSONDecodeError
            # This aliases json.JSONDecodeError and simplejson.JSONDecodeError
            raise RequestsJSONDecodeError(e.msg, e.doc, e.pos) from e

    # A to jest zabrane z crossref.restful.Works
    def doi(self, doi, only_message=True):
        try:
            doi = doi_do_zapytania(doi)
        except NiepoprawnyDOI:
            # DOI, który wyszedłby poza ``/works/`` albo zmienił zapytanie —
            # dla CrossRef to po prostu nieznany DOI.
            return None
        request_url = build_url_endpoint("/".join([self.ENDPOINT, doi]))
        request_params = {}
        result = self.do_http_request(
            "get",
            request_url,
            data=request_params,
            custom_header=self.custom_header,
            timeout=self.timeout,
        )

        if result.status_code == 404:
            return None

        # Odpowiedź błędu (429 — limit zapytań, 503 — serwis niedostępny)
        # bywa poprawnym JSON-em bez klucza ``message``; odczyt ``message``
        # kończył się ``KeyError``. Zgłaszamy błąd HTTP, który wołający
        # obsługują jak każdy inny błąd połączenia z CrossRef.
        if result.status_code >= 400:
            raise HTTPError(
                f"CrossRef zwrócił błąd HTTP {result.status_code} dla DOI {doi}",
                response=result,
            )

        if result.headers.get("content-encoding", "") == "gzip" and (
            result.content[:2] == b"\x1f\x8b"
        ):
            # Treść zakodowana gzip podwójnie (urllib3 zdjął jedną warstwę).
            try:
                content = _rozpakuj_gzip_z_limitem(result.content)
            except zlib.error:
                content = None
            if content is not None:
                result = bezpieczny_http.wczytaj_json(content)
                if not _rekord_pracy(result, doi):
                    return None
                return result["message"] if only_message is True else content

        result = bezpieczny_http.json_odpowiedzi(result)
        if not _rekord_pracy(result, doi):
            return None

        return result["message"] if only_message is True else result
