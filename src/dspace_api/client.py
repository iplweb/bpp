import types
from urllib.parse import urljoin, urlsplit

import requests
from dspace_rest_client.client import DSpaceClient as RawDSpaceClient
from dspace_rest_client.models import Bundle, Item

from dspace_api.polaczenie import przypnij_adres_uczelni


class DSpaceAuthError(RuntimeError):
    pass


class DSpaceApiError(RuntimeError):
    """DSpace odpowiedział kodem błędu albo nieczytelną treścią."""


class DSpaceBrakDostepu(DSpaceApiError):
    """DSpace odmówił dostępu (HTTP 401/403) — zasób wymaga zalogowania."""


#: Wyjątki, którymi kończy się nieudana rozmowa z DSpace: brak sieci,
#: timeout, błąd logowania, błędna odpowiedź API. Tylko te łapiemy tam,
#: gdzie brak połączenia z DSpace ma nie blokować pracy (np. podpowiedzi
#: w adminie).
BLEDY_DSPACE = (requests.RequestException, DSpaceAuthError, DSpaceApiError)

#: Domyślny limit czasu żądań do DSpace: (połączenie, odczyt) w sekundach.
#: ``requests`` bez timeoutu czeka w nieskończoność — zawieszony serwer
#: blokowałby worker Celery. Odczyt z zapasem na wgrywanie dużych plików.
DOMYSLNY_TIMEOUT = (10, 300)

#: Najwięcej stron jednej listy HAL. Lista bundli, kolekcji czy pól
#: rejestru to kilka stron; limit chroni przed serwerem, który w ``next``
#: odsyła w kółko kolejne strony.
MAKS_STRON = 1000

_DOMYSLNE_PORTY = {"https": 443, "http": 80}


class DSpaceObcyAdres(DSpaceApiError):
    """Żądanie albo przekierowanie poza serwer DSpace uczelni."""


def _serwer(url):
    """``(schemat, host, port)`` adresu — do porównania serwerów."""
    czesci = urlsplit(url)
    schemat = (czesci.scheme or "").lower()
    try:
        port = czesci.port
    except ValueError:
        return None
    return (
        schemat,
        (czesci.hostname or "").lower().rstrip("."),
        port or _DOMYSLNE_PORTY.get(schemat),
    )


class DSpaceClient:
    """Otoczka na dspace-rest-client skonfigurowana z obiektu Uczelnia."""

    def __init__(self, uczelnia):
        self.uczelnia = uczelnia
        self._raw = RawDSpaceClient(
            api_endpoint=uczelnia.dspace_api_endpoint,
            username=uczelnia.dspace_api_username,
            password=uczelnia.dspace_api_password,
        )
        self._timeout = DOMYSLNY_TIMEOUT
        session = getattr(self._raw, "session", None)
        if session is not None:
            # Połączenie bezpośrednie po IP (``Uczelnia.dspace_adres_ip``).
            przypnij_adres_uczelni(session, uczelnia)
        if isinstance(session, requests.Session):
            self._pilnuj_sesji(session)

    def _pilnuj_sesji(self, session):
        """Każde żądanie sesji (także z paginacji biblioteki i linków HAL
        z odpowiedzi) tylko do serwera z ``dspace_api_endpoint`` i z limitem
        czasu.

        Sesja niesie stały nagłówek ``Authorization: Bearer`` i token XSRF.
        Adres kolejnej strony (``_links.next.href``) i przekierowania podaje
        serwer — bez tej kontroli wrogi lub podstawiony serwer mógłby wysłać
        token pod dowolny adres (także w sieci wewnętrznej)."""
        serwer = _serwer(self.uczelnia.dspace_api_endpoint or "")
        oryginalne_request = session.request

        def request(method, url, *args, **kwargs):
            self._sprawdz_serwer(serwer, url)
            if kwargs.get("timeout") is None:
                kwargs["timeout"] = self._timeout
            return oryginalne_request(method, url, *args, **kwargs)

        def sprawdz_przekierowanie(resp, *args, **kwargs):
            if resp.is_redirect:
                cel = urljoin(resp.url, resp.headers.get("location", ""))
                self._sprawdz_serwer(serwer, cel)
            return resp

        session.request = request
        session.hooks["response"].append(sprawdz_przekierowanie)

    @staticmethod
    def _sprawdz_serwer(serwer, url):
        if serwer is None or _serwer(url) != serwer:
            raise DSpaceObcyAdres(
                f"Odmowa: adres {str(url)[:200]} jest poza serwerem DSpace uczelni."
            )

    def authenticate(self):
        ok = self._raw.authenticate()
        if not ok:
            raise DSpaceAuthError(
                f"Logowanie do DSpace {self.uczelnia.dspace_api_endpoint} "
                f"nie powiodło się."
            )
        return ok

    def create_item(self, collection_uuid, dc_dict):
        item = Item({"metadata": dc_dict, "inArchive": True})
        created = self._raw.create_item(parent=str(collection_uuid), item=item)
        uuid = getattr(created, "uuid", None)
        if not uuid:
            # dspace-rest-client połyka błędy HTTP (np. 500 z DSpace) i zwraca
            # pusty obiekt — bez UUID dalsze kroki (bitstreamy, kolekcje)
            # szłyby pod adres /items/None/….
            raise DSpaceApiError(
                f"DSpace nie utworzył rekordu w kolekcji {collection_uuid} "
                "(brak UUID w odpowiedzi; szczegóły w logu serwera DSpace)"
            )
        return uuid, getattr(created, "handle", "") or ""

    def fetch_handle(self, item_uuid):
        """Pobierz handle (trwały identyfikator) istniejącego itemu — używane
        do backfillu rekordów wysłanych zanim zaczęliśmy zapisywać handle."""
        item = self._raw.get_item(str(item_uuid))
        return getattr(item, "handle", "") or ""

    def fetch_collections(self, timeout=4):
        """Zwróć listę kolekcji DSpace tej uczelni jako ``[{uuid, name}, ...]``.

        Odpytuje API na żywo (bez cache). Każde żądanie HTTP ma narzucony
        ``timeout`` (w sekundach), żeby formularz admina nie wisiał, gdy DSpace
        jest nieosiągalny."""
        self._ustaw_timeout(timeout)
        self.authenticate()
        kolekcje = []
        for c in self._raw.get_collections_iter():
            kolekcje.append({"uuid": str(c.uuid), "name": c.name or str(c.uuid)})
        return kolekcje

    def _ustaw_timeout(self, timeout):
        """Zmień limit czasu żądań sesji (domyślnie :data:`DOMYSLNY_TIMEOUT`).

        ``requests.Session`` nie ma timeoutu domyślnego — wstawia go owijka
        ``session.request`` z :meth:`_pilnuj_sesji`."""
        self._timeout = timeout

    def _get_json(self, url, params=None):
        r = self._raw.api_get(url, params=params)
        if r.status_code in (401, 403):
            raise DSpaceBrakDostepu(
                f"DSpace odmówił dostępu (HTTP {r.status_code}) do {url}"
            )
        if r.status_code != 200:
            raise DSpaceApiError(
                f"DSpace zwrócił HTTP {r.status_code} dla {url}: {r.text[:200]}"
            )
        try:
            return r.json()
        except ValueError as e:
            raise DSpaceApiError(f"Nieczytelna odpowiedź DSpace dla {url}") from e

    def _stronicuj(self, url, klucz, params=None):
        """Przejdź wszystkie strony listy HAL; zwraca elementy
        ``_embedded[klucz]`` (``klucz=None`` — pierwsza lista w ``_embedded``,
        gdy nazwa klucza zależy od wersji DSpace)."""
        params = dict(params or {})
        params.setdefault("size", 100)
        odwiedzone = set()
        while url:
            if url in odwiedzone or len(odwiedzone) >= MAKS_STRON:
                raise DSpaceApiError(
                    f"DSpace: stronicowanie listy {str(url)[:200]} nie kończy "
                    f"się (powtórzona strona albo ponad {MAKS_STRON} stron)."
                )
            odwiedzone.add(url)
            dane = self._get_json(url, params)
            embedded = dane.get("_embedded", {})
            if klucz is None:
                listy = [v for v in embedded.values() if isinstance(v, list)]
                yield from (listy[0] if listy else [])
            else:
                yield from embedded.get(klucz, [])
            url = dane.get("_links", {}).get("next", {}).get("href")
            # link „next” zawiera już wszystkie parametry kolejnej strony
            params = None

    def fetch_metadata_fields(self, timeout=4, zaloguj=False):
        """Zwróć zbiór nazw pól z rejestru metadanych DSpace
        (``schemat.element[.kwalifikator]``).

        Rejestr jest w DSpace publiczny, więc czytamy go bez logowania —
        logowanie przy każdym otwarciu formularza to zbędne zapytania
        i dodatkowy powód do błędu (odrzucone logowanie blokowało podpowiedzi
        i sprawdzanie pól, choć sam rejestr był dostępny). Logujemy się
        dopiero, gdy DSpace odmówi dostępu (401/403), a uczelnia ma login API.
        Schematy z ``/core/metadataschemas``, pola każdego schematu
        z ``/core/metadatafields/search/bySchema`` (z paginacją).

        ``zaloguj`` — najpierw zaloguj się (gdy uczelnia ma login API):
        tak sprawdzamy dane logowania przy pobieraniu rejestru do zapisania
        w BPP."""
        self._ustaw_timeout(timeout)
        if zaloguj and self.uczelnia.dspace_api_username:
            self.authenticate()
            return self._pola_rejestru()
        try:
            return self._pola_rejestru()
        except DSpaceBrakDostepu:
            if not self.uczelnia.dspace_api_username:
                raise
        self.authenticate()
        return self._pola_rejestru()

    def _pola_rejestru(self):
        api = self.uczelnia.dspace_api_endpoint.rstrip("/")
        pola = set()
        for schemat in self._stronicuj(
            f"{api}/core/metadataschemas", "metadataschemas"
        ):
            prefix = schemat.get("prefix")
            if not prefix:
                continue
            for pole in self._stronicuj(
                f"{api}/core/metadatafields/search/bySchema",
                "metadatafields",
                {"schema": prefix},
            ):
                nazwa = f"{prefix}.{pole.get('element')}"
                if pole.get("qualifier"):
                    nazwa += f".{pole['qualifier']}"
                pola.add(nazwa)
        return pola

    # --- Kolekcje zmapowane itemu (mappedCollections) ----------------------
    # RestContract items.md: GET/POST (text/uri-list)
    # /api/core/items/{uuid}/mappedCollections, DELETE …/{collection_uuid};
    # POST i DELETE zwracają 204 (także gdy nic się nie zmieniło), 422 gdy
    # kolekcja nie istnieje albo jest właścicielską.

    def _api(self):
        return self.uczelnia.dspace_api_endpoint.rstrip("/")

    def get_mapped_collections(self, item_uuid):
        """Zbiór UUID (str) kolekcji, do których item jest zmapowany."""
        url = f"{self._api()}/core/items/{item_uuid}/mappedCollections"
        return {str(c["uuid"]) for c in self._stronicuj(url, None) if c.get("uuid")}

    def get_owning_collection(self, item_uuid):
        """UUID (str) kolekcji właścicielskiej itemu albo ``None``."""
        dane = self._get_json(f"{self._api()}/core/items/{item_uuid}/owningCollection")
        uuid = (dane or {}).get("uuid")
        return str(uuid) if uuid else None

    def map_collection(self, item_uuid, collection_uuid):
        url = f"{self._api()}/core/items/{item_uuid}/mappedCollections"
        uri = f"{self._api()}/core/collections/{collection_uuid}"
        r = self._raw.api_post_uri(url, None, uri)
        if r.status_code != 204:
            raise DSpaceApiError(
                f"Mapowanie itemu {item_uuid} do kolekcji {collection_uuid} "
                f"nie powiodło się: HTTP {r.status_code} {r.text[:200]}"
            )

    def unmap_collection(self, item_uuid, collection_uuid):
        url = (
            f"{self._api()}/core/items/{item_uuid}/mappedCollections/{collection_uuid}"
        )
        r = self._raw.api_delete(url, None)
        if r.status_code != 204:
            raise DSpaceApiError(
                f"Odmapowanie itemu {item_uuid} z kolekcji {collection_uuid} "
                f"nie powiodło się: HTTP {r.status_code} {r.text[:200]}"
            )

    def pobierz_item(self, item_uuid):
        """Bieżący stan itemu (``GET /core/items/{uuid}``) jako słownik
        z odpowiedzi DSpace REST — m.in. ``metadata``."""
        return self._get_json(f"{self._raw.API_ENDPOINT}/core/items/{item_uuid}")

    def patch_item(self, item_uuid, dc_dict, zarzadzane=(), item=None):
        """Zastąp metadane istniejącego itemu (``PUT /core/items/{uuid}``).

        ``dspace-rest-client.update_item`` potrzebuje linku ``self`` z
        odpowiedzi API — dla Itemu zbudowanego lokalnie jest pusty, więc
        biblioteka tylko logowała błąd i nic nie wysyłała, a eksport
        raportował „zaktualizowano”. Dlatego: pobierz item, podmień
        metadane, wyślij PUT i sprawdź status sami. Pola, których BPP nie
        wysyła (np. ``dc.identifier.uri``, daty DSpace), zostają z itemu.

        ``zarzadzane`` — pola DSpace, którymi zarządza BPP (włączone
        w mapowaniu i wysłane ostatnio albo wysyłane teraz, patrz
        ``dspace_api.konflikty.pola_zarzadzane``): te, których nie ma
        w ``dc_dict`` (np. skasowane w BPP streszczenie), są z itemu usuwane.
        Pozostałych pól (np. wpisanych ręcznie w DSpace) BPP nie rusza.

        ``item`` — stan itemu pobrany już przez :meth:`pobierz_item` (eksport
        porównuje go z ostatnią wysyłką przed PUT); bez niego item jest
        pobierany tutaj."""
        url = f"{self._raw.API_ENDPOINT}/core/items/{item_uuid}"
        dane = dict(item) if item is not None else self._get_json(url)
        metadane = dict(dane.get("metadata") or {})
        for pole in zarzadzane:
            if pole not in dc_dict:
                metadane.pop(pole, None)
        metadane.update(dc_dict)
        dane["metadata"] = metadane
        for klucz in ("lastModified", "_links", "_embedded"):
            dane.pop(klucz, None)
        r = self._raw.api_put(url, params=None, json=dane)
        if r.status_code in (401, 403):
            raise DSpaceBrakDostepu(
                f"DSpace odmówił dostępu (HTTP {r.status_code}) do {url}"
            )
        if r.status_code != 200:
            raise DSpaceApiError(
                f"DSpace zwrócił HTTP {r.status_code} dla {url}: {r.text[:200]}"
            )
        return item_uuid

    def ustaw_wycofanie(self, item_uuid, wycofany, timeout=30):
        """Wycofaj (``wycofany=True``) albo przywróć (``False``) item w DSpace.

        DSpace 7+ REST (RestContract, items.md, „withdraw” / „reinstate”):
        ``PATCH /api/core/items/{uuid}`` z treścią
        ``[{"op": "replace", "path": "/withdrawn", "value": true|false}]``;
        wymaga konta administratora. Biblioteka ``dspace-rest-client``
        połyka błędy HTTP (zwraca surową odpowiedź), więc status sprawdzamy
        sami. Wymaga wcześniejszego ``authenticate()``."""
        self._ustaw_timeout(timeout)
        url = f"{self.uczelnia.dspace_api_endpoint.rstrip('/')}/core/items/{item_uuid}"
        r = self._raw.api_patch(url, "replace", "/withdrawn", bool(wycofany))
        if r is None:
            raise DSpaceApiError(f"Nie wysłano żądania PATCH do {url}")
        if r.status_code in (401, 403):
            raise DSpaceBrakDostepu(
                f"DSpace odmówił dostępu (HTTP {r.status_code}) do {url}"
            )
        if r.status_code != 200:
            raise DSpaceApiError(
                f"DSpace zwrócił HTTP {r.status_code} dla {url}: {r.text[:200]}"
            )

    def ensure_bundle(self, item_uuid, name="ORIGINAL"):
        """Bundle ``name`` itemu: istniejący, a gdy go nie ma — nowy.

        Wcześniej bundle był tworzony przy każdym wgrywaniu plików (przy
        każdej aktualizacji kolejny ORIGINAL). Biblioteka w ``create_bundle``
        i ``create_bitstream`` czyta ``parent.uuid`` / ``bundle.uuid`` i
        ``bundle.name`` — samego UUID jako napisu nie przyjmuje."""
        url = f"{self._api()}/core/items/{item_uuid}/bundles"
        for zasob in self._stronicuj(url, "bundles"):
            if zasob.get("name") == name and zasob.get("uuid"):
                return Bundle(zasob)
        bundle = self._raw.create_bundle(
            parent=types.SimpleNamespace(uuid=str(item_uuid)), name=name
        )
        if not getattr(bundle, "uuid", None):
            raise DSpaceApiError(
                f"DSpace nie utworzył bundle „{name}” w itemie {item_uuid}"
            )
        return bundle

    def create_bitstream(self, bundle, element):
        """Wgraj plik ``element`` (``bpp.Element_Repozytorium``) do ``bundle``
        (obiekt z ``ensure_bundle``); zwraca UUID bitstreamu. Biblioteka
        wysyła plik spod ścieżki na dysku (multipart)."""
        import mimetypes

        nazwa = element.nazwa_pliku or element.plik.name.rsplit("/", 1)[-1]
        mime, _ = mimetypes.guess_type(nazwa)
        created = self._raw.create_bitstream(
            bundle=bundle,
            name=nazwa,
            path=element.plik.path,
            mime=mime or "application/octet-stream",
            metadata={},
        )
        uuid = getattr(created, "uuid", None)
        if not uuid:
            # dspace-rest-client przy odpowiedzi innej niż 200/201 tylko loguje
            # błąd i zwraca None — bez wyjątku eksport zapisałby plik w mapie
            # bitstreamów jako wgrany (z UUID None) i nigdy by go nie dograł.
            raise DSpaceApiError(
                f"DSpace nie przyjął pliku „{nazwa}” (brak UUID bitstreamu "
                "w odpowiedzi; szczegóły w logu serwera DSpace)"
            )
        return uuid

    def delete_bitstream(self, bitstream_uuid):
        """Usuń bitstream (``DELETE /core/bitstreams/{uuid}``). 404 — już go
        nie ma, czyli cel osiągnięty; każdy inny kod niż 204 to wyjątek, żeby
        plik usunięty albo ukryty w BPP nie został po cichu publiczny w DSpace.

        Biblioteka nie ma ``delete_bitstream``, a jej ``delete_dso`` przyjmuje
        tylko obiekt albo ``url=`` — dla samego UUID loguje błąd i nic nie
        usuwa — więc wysyłamy DELETE sami."""
        url = f"{self._api()}/core/bitstreams/{bitstream_uuid}"
        r = self._raw.api_delete(url, None)
        if r is None:
            raise DSpaceApiError(f"Nie wysłano żądania DELETE do {url}")
        if r.status_code in (204, 404):
            return
        if r.status_code in (401, 403):
            raise DSpaceBrakDostepu(
                f"DSpace odmówił dostępu (HTTP {r.status_code}) do {url}"
            )
        raise DSpaceApiError(
            f"Usunięcie bitstreamu {bitstream_uuid} nie powiodło się: "
            f"HTTP {r.status_code} {r.text[:200]}"
        )
