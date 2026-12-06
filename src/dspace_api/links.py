"""Budowanie publicznych linków do rekordów w repozytorium DSpace.

Link składamy z handle rekordu. Domyślnie przez lokalny resolver danej
instalacji: ``{baza}/handle/{handle}``, gdzie ``baza`` to adres API uczelni po
odcięciu sufiksu ``/server/api``. Lokalny resolver zawsze działa dla danej
instalacji — w przeciwieństwie do globalnego ``hdl.handle.net``, który wymaga
prefiksu zarejestrowanego w CNRI i serwera handle osiągalnego z internetu.
Dlatego ``hdl.handle.net`` jest opcją uczelni (``dspace_link_przez_hdl``).

Źródła linku dla rekordu (jeden link na uczelnię):

1. udana wysyłka z BPP (``SentToDSpace``) z handle,
2. zatwierdzony odpowiednik (``Odpowiednik_DSpace``) — handle, a gdy go brak,
   zapisany adres rekordu w repozytorium (FD#658)."""

from __future__ import annotations

HDL_RESOLVER = "https://hdl.handle.net"


def _frontend_base(endpoint: str) -> str:
    """Adres frontu DSpace wyprowadzony z adresu API."""
    base = (endpoint or "").strip().rstrip("/")
    if base.endswith("/server/api"):
        base = base[: -len("/server/api")]
    return base.rstrip("/")


def url_z_handle(uczelnia, handle: str) -> str | None:
    """Publiczny URL rekordu o danym handle w repozytorium uczelni.

    ``None``, gdy brak handle albo (przy lokalnym resolverze) brak adresu
    API DSpace uczelni."""
    handle = (handle or "").strip()
    if not handle:
        return None
    if getattr(uczelnia, "dspace_link_przez_hdl", False):
        return f"{HDL_RESOLVER}/{handle}"
    base = _frontend_base(uczelnia.dspace_api_endpoint)
    if not base:
        return None
    return f"{base}/handle/{handle}"


def public_url_for_sent(sent) -> str | None:
    """Publiczny URL rekordu w repozytorium na podstawie ``SentToDSpace``.

    Zwraca ``None``, gdy brak handle lub brak skonfigurowanego endpointu."""
    return url_z_handle(sent.uczelnia, sent.dspace_handle)


def public_url_for_odpowiednik(odp) -> str | None:
    """Publiczny URL zatwierdzonego odpowiednika: handle ma pierwszeństwo,
    w drugiej kolejności zapisany adres rekordu w repozytorium."""
    url = url_z_handle(odp.uczelnia, odp.handle)
    if url:
        return url
    return (odp.url or "").strip() or None


def public_links_for_rec(rec) -> list[tuple]:
    """Lista ``(Uczelnia, url)`` — po jednym linku na uczelnię.

    Jeden rekord może mieć odpowiedniki w DSpace wielu uczelni — zwracamy
    wszystkie rozwiązywalne linki. Wysyłka z BPP ma pierwszeństwo przed
    odpowiednikiem znalezionym/wpisanym w BPP."""
    from django.contrib.contenttypes.models import ContentType

    from dspace_api.models import Odpowiednik_DSpace, SentToDSpace

    ct = ContentType.objects.get_for_model(rec)
    wyniki = {}
    qs = SentToDSpace.objects.filter(
        content_type=ct, object_id=rec.pk, submitted_successfully=True
    ).select_related("uczelnia")
    for sent in qs:
        url = public_url_for_sent(sent)
        if url:
            wyniki.setdefault(sent.uczelnia_id, (sent.uczelnia, url))

    odpowiedniki = Odpowiednik_DSpace.objects.filter(
        content_type=ct, object_id=rec.pk
    ).select_related("uczelnia")
    for odp in odpowiedniki:
        if odp.uczelnia_id in wyniki:
            continue
        url = public_url_for_odpowiednik(odp)
        if url:
            wyniki[odp.uczelnia_id] = (odp.uczelnia, url)
    return list(wyniki.values())
