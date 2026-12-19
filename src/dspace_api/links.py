"""Budowanie publicznych linków do rekordów w repozytorium DSpace.

Link składamy z handle rekordu. Domyślnie przez lokalny resolver danej
instalacji: ``{baza}/handle/{handle}``, gdzie ``baza`` to adres API uczelni po
odcięciu sufiksu ``/server/api``. Lokalny resolver zawsze działa dla danej
instalacji — w przeciwieństwie do globalnego ``hdl.handle.net``, który wymaga
prefiksu zarejestrowanego w CNRI i serwera handle osiągalnego z internetu.
Dlatego ``hdl.handle.net`` jest opcją uczelni (``dspace_link_przez_hdl``).

Gdy repozytorium nie używa handle (``dspace_uzywa_handle`` odznaczone — np.
zaślepkowy prefiks 123456789), BPP handle nie zapisuje ani nie pokazuje,
a link składa z UUID rekordu: ``{baza}/items/{uuid}``. UUID jest też
zapasowym źródłem linku, gdy handle rekordu nie jest znany.

Źródła linku dla rekordu (jeden link na uczelnię):

1. udana wysyłka z BPP (``SentToDSpace``) — handle, a gdy go brak (albo
   repozytorium handle nie używa), UUID itemu,
2. zatwierdzony odpowiednik (``Odpowiednik_DSpace``) — handle, a gdy go brak,
   zapisany adres rekordu w repozytorium (FD#658) — także wpisany ręcznie
   w formularzu rekordu (``rozpoznaj_link_do_repozytorium``)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator

HDL_RESOLVER = "https://hdl.handle.net"


def _frontend_base(endpoint: str) -> str:
    """Adres frontu DSpace wyprowadzony z adresu API."""
    base = (endpoint or "").strip().rstrip("/")
    if base.endswith("/server/api"):
        base = base[: -len("/server/api")]
    return base.rstrip("/")


def uzywa_handle(uczelnia) -> bool:
    """Czy repozytorium uczelni używa handle (domyślnie tak)."""
    return getattr(uczelnia, "dspace_uzywa_handle", True)


def handle_do_zapisu(uczelnia, handle: str) -> str:
    """Handle, który BPP może zapisać dla rekordu repozytorium uczelni —
    pusty, gdy repozytorium handle nie używa (np. zaślepka 123456789/…)."""
    if not uzywa_handle(uczelnia):
        return ""
    return (handle or "").strip()


def url_z_uuid(uczelnia, dspace_uuid) -> str | None:
    """Publiczny URL rekordu o danym UUID: ``{baza}/items/{uuid}``.

    ``None``, gdy brak UUID albo brak adresu API DSpace uczelni."""
    if not dspace_uuid:
        return None
    base = _frontend_base(uczelnia.dspace_api_endpoint)
    if not base:
        return None
    return f"{base}/items/{dspace_uuid}"


def url_z_handle(uczelnia, handle: str) -> str | None:
    """Publiczny URL rekordu o danym handle w repozytorium uczelni.

    ``None``, gdy brak handle, repozytorium nie używa handle albo (przy
    lokalnym resolverze) brak adresu API DSpace uczelni."""
    handle = (handle or "").strip()
    if not handle or not uzywa_handle(uczelnia):
        return None
    if getattr(uczelnia, "dspace_link_przez_hdl", False):
        return f"{HDL_RESOLVER}/{handle}"
    base = _frontend_base(uczelnia.dspace_api_endpoint)
    if not base:
        return None
    return f"{base}/handle/{handle}"


def url_rekordu(uczelnia, handle: str = "", dspace_uuid=None) -> str | None:
    """Publiczny URL rekordu: z handle, a gdy się nie da — z UUID."""
    return url_z_handle(uczelnia, handle) or url_z_uuid(uczelnia, dspace_uuid)


def adres_rekordu_w_bpp(rec, uczelnia) -> str | None:
    """Absolutny adres publicznej strony rekordu w BPP uczelni.

    Domena z ``Site`` uczelni (jak ``WebsiteURL`` w OAI-PMH CERIF), ścieżka
    z ``get_absolute_url`` rekordu — ta sama strona co link „na stronie”.
    ``None``, gdy uczelnia nie ma przypisanej domeny."""
    if uczelnia is None or not getattr(uczelnia, "site_id", None):
        return None
    domena = (uczelnia.site.domain or "").strip().rstrip("/")
    if not domena:
        return None
    return f"https://{domena}{rec.get_absolute_url()}"


def public_url_for_sent(sent) -> str | None:
    """Publiczny URL rekordu w repozytorium na podstawie ``SentToDSpace``.

    Z handle, a gdy go brak (albo repozytorium nie używa handle) — z UUID
    itemu. ``None``, gdy nie ma ani jednego, ani drugiego albo brak
    skonfigurowanego endpointu."""
    return url_rekordu(sent.uczelnia, sent.dspace_handle, sent.dspace_uuid)


def public_url_for_odpowiednik(odp) -> str | None:
    """Publiczny URL zatwierdzonego odpowiednika: handle ma pierwszeństwo,
    w drugiej kolejności zapisany adres rekordu w repozytorium, na końcu
    adres z UUID rekordu."""
    url = url_z_handle(odp.uczelnia, odp.handle)
    if url:
        return url
    return (odp.url or "").strip() or url_z_uuid(odp.uczelnia, odp.dspace_uuid)


@dataclass
class LinkRekordu:
    """Link rekordu do repozytorium jednej uczelni wraz ze źródłem.

    ``sent`` — wysyłka z BPP, z której pochodzi link (wtedy ma pierwszeństwo);
    ``odpowiednik`` — zatwierdzony odpowiednik uczelni (jeśli jest, także gdy
    przesłania go wysyłka albo nie da się z niego zbudować linku)."""

    uczelnia: object
    url: str | None = None
    sent: object | None = None
    odpowiednik: object | None = None


def linki_rekordu(rec) -> dict:
    """Słownik ``uczelnia_id → LinkRekordu`` — wszystko, co wiadomo
    o linkach rekordu do repozytoriów uczelni.

    Wysyłka z BPP ma pierwszeństwo przed odpowiednikiem znalezionym/wpisanym
    w BPP. Wpis bez ``url`` to odpowiednik, z którego nie da się zbudować
    linku (sam handle, a uczelnia nie ma adresu repozytorium)."""
    from django.contrib.contenttypes.models import ContentType

    from dspace_api.models import Odpowiednik_DSpace, SentToDSpace

    ct = ContentType.objects.get_for_model(rec)
    wyniki = {}
    # Bez select_related("uczelnia"): to zapytanie leci na KAŻDEJ stronie
    # rekordu, a prawie zawsze nic nie zwraca. Złączenie z Uczelnią (ok. 130
    # kolumn) mnożyło tekst SQL i czas planowania; uczelnię znalezionego
    # wpisu dociąga FK (Uczelnia jest w cacheops).
    qs = SentToDSpace.objects.filter(
        content_type=ct, object_id=rec.pk, submitted_successfully=True
    )
    for sent in qs:
        url = public_url_for_sent(sent)
        if url and sent.uczelnia_id not in wyniki:
            wyniki[sent.uczelnia_id] = LinkRekordu(sent.uczelnia, url, sent=sent)

    odpowiedniki = Odpowiednik_DSpace.objects.filter(content_type=ct, object_id=rec.pk)
    for odp in odpowiedniki:
        if odp.uczelnia_id in wyniki:
            wyniki[odp.uczelnia_id].odpowiednik = odp
            continue
        wyniki[odp.uczelnia_id] = LinkRekordu(
            odp.uczelnia, public_url_for_odpowiednik(odp), odpowiednik=odp
        )
    return wyniki


def public_links_for_rec(rec) -> list[tuple]:
    """Lista ``(Uczelnia, url)`` — po jednym linku na uczelnię.

    Jeden rekord może mieć odpowiedniki w DSpace wielu uczelni — zwracamy
    wszystkie rozwiązywalne linki. Wysyłka z BPP ma pierwszeństwo przed
    odpowiednikiem znalezionym/wpisanym w BPP."""
    return [(lr.uczelnia, lr.url) for lr in linki_rekordu(rec).values() if lr.url]


# --- Ręcznie wpisany link do rekordu w repozytorium ------------------------

# Handle: ``prefiks/sufiks``, np. ``11315/31255`` albo ``20.500.12345/678``.
_HANDLE_RE = re.compile(r"^\d+(?:\.\d+)*/[^\s/?#]+$")
_HANDLE_W_SCIEZCE_RE = re.compile(r"/handle/(\d+(?:\.\d+)*/[^/?#\s]+)")
_HDL_RE = re.compile(
    r"^https?://(?:hdl\.handle\.net|handle\.net)/(\d+(?:\.\d+)*/[^/?#\s]+)",
    re.IGNORECASE,
)
_UUID_RE = re.compile(
    r"/(?:items|entities/[^/]+)/"
    r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})",
    re.IGNORECASE,
)


@dataclass
class LinkDoRepozytorium:
    """Rozpoznany, ręcznie wpisany adres rekordu w repozytorium."""

    handle: str = ""
    dspace_uuid: str | None = None
    url: str = ""


def rozpoznaj_link_do_repozytorium(tekst: str) -> LinkDoRepozytorium:
    """Rozpoznaj wklejony adres rekordu w repozytorium DSpace albo sam handle.

    Obsługiwane: ``https://repo/items/<uuid>``, ``https://repo/entities/<typ>/
    <uuid>``, ``https://repo/handle/123/456``, ``https://hdl.handle.net/123/456``,
    sam handle ``123/456`` oraz dowolny inny adres http(s) (zapisany jako
    adres rekordu). Rzuca ``ValidationError`` dla innych wartości."""
    tekst = (tekst or "").strip()
    if not tekst:
        raise ValidationError("Wpisz adres rekordu w repozytorium.")

    if _HANDLE_RE.match(tekst):
        return LinkDoRepozytorium(handle=tekst)

    if urlparse(tekst).scheme.lower() not in ("http", "https"):
        raise ValidationError(
            "Wklej pełny adres pracy w repozytorium (zaczynający się od "
            "https://) albo sam handle, np. 11315/31255."
        )
    try:
        URLValidator(schemes=["http", "https"])(tekst)
    except ValidationError:
        raise ValidationError(
            "To nie jest poprawny adres strony internetowej."
        ) from None
    if len(tekst) > 1024:
        raise ValidationError("Adres jest za długi (maks. 1024 znaki).")

    wynik = LinkDoRepozytorium(url=tekst)
    if m := _HDL_RE.match(tekst):
        wynik.handle = m.group(1)
    elif m := _HANDLE_W_SCIEZCE_RE.search(urlparse(tekst).path):
        wynik.handle = m.group(1)
    if m := _UUID_RE.search(urlparse(tekst).path):
        wynik.dspace_uuid = m.group(1).lower()
    return wynik
