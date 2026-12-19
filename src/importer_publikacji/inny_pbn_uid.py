"""Autor z innym PBN UID to nie jest dopasowanie (FD#512).

Gdy wiersz importu ma identyfikator osoby w PBN, a autor w BPP ma inny, to
według PBN są to dwie różne osoby. Importer nigdy nie łączy ich sam; może to
zrobić tylko redaktor, zaznaczając „Tak, wybieram osobę z innym PBN UID”.

Zgoda dotyczy konkretnej pary identyfikatorów — po zmianie któregokolwiek
z nich przestaje obowiązywać. Trzymana jest w ``ImportedAuthor.pochodzenie``.
"""

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

from bpp import const
from import_common.core.autor import PEWNOSC_MIN_AUTOMATYCZNA

from .models import ImportedAuthor

KLUCZ_ZGODY = "zgoda_inny_pbn_uid"


def inny_pbn_uid(imported, autor) -> bool:
    """Czy wiersz i autor BPP mają RÓŻNE identyfikatory osoby w PBN.

    Brak identyfikatora po którejś stronie to nie sprzeczność."""
    return bool(
        autor is not None
        and imported.pbn_uid
        and autor.pbn_uid_id
        and autor.pbn_uid_id != imported.pbn_uid
    )


def jest_zgoda(imported, autor) -> bool:
    zgoda = (imported.pochodzenie or {}).get(KLUCZ_ZGODY) or {}
    return (zgoda.get("osoba"), zgoda.get("autor")) == (
        imported.pbn_uid,
        autor.pbn_uid_id,
    )


def zapisz_zgode(imported, autor, user) -> None:
    """Zapamiętaj (bez zapisu do bazy) jawny wybór osoby z innym PBN UID."""
    imported.pochodzenie = {
        **(imported.pochodzenie or {}),
        KLUCZ_ZGODY: {
            "osoba": imported.pbn_uid,
            "autor": autor.pbn_uid_id,
            "kto": user.get_username(),
        },
    }


def bez_zgody(imported) -> bool:
    """Czy wiersz wskazuje autora z innym PBN UID bez zgody redaktora."""
    autor = imported.matched_autor
    return inny_pbn_uid(imported, autor) and not jest_zgoda(imported, autor)


def wiersze_bez_zgody(session) -> list:
    return [
        imported
        for imported in session.authors.exclude(pbn_uid="")
        .exclude(matched_autor=None)
        .select_related("matched_autor")
        if bez_zgody(imported)
    ]


def imiennicy(imported) -> list:
    """Autorzy BPP pasujący do niedopasowanego wiersza nazwiskiem albo
    ORCID-em, ale z innym PBN UID. Wśród nich mógłby powstać duplikat, więc
    takiego autora nie tworzymy zbiorczo."""
    if imported.match_status != ImportedAuthor.MatchStatus.UNMATCHED:
        return []
    return [
        kandydat.autor
        for kandydat in imported.candidates.all()
        if kandydat.pewnosc >= PEWNOSC_MIN_AUTOMATYCZNA
        and inny_pbn_uid(imported, kandydat.autor)
    ]


def komunikat(problemy) -> str:
    lista = "; ".join(
        f"{i.display_name} (PBN UID {i.pbn_uid}) → {i.matched_autor} "
        f"(PBN UID {i.matched_autor.pbn_uid_id})"
        for i in problemy
    )
    return _(
        "Autor w BPP ma inny PBN UID niż osoba w danych pracy — to nie jest "
        "dopasowanie. W kroku „Autorzy” kliknij „Edytuj” i wybierz właściwego "
        "autora albo zaznacz „Tak, wybieram osobę z innym PBN UID”: "
        "%(lista)s."
    ) % {"lista": lista}


def waliduj_pbn_uid_sesji(session) -> None:
    """Nie twórz pracy z autorem o innym PBN UID bez zgody redaktora."""
    problemy = wiersze_bez_zgody(session)
    if problemy:
        raise ValidationError(komunikat(problemy))


def url_osoby_w_pbn(session, pbn_uid) -> str:
    uczelnia = session.uczelnia
    if not pbn_uid or uczelnia is None or not uczelnia.pbn_api_root:
        return ""
    return const.LINK_PBN_DO_AUTORA.format(
        pbn_api_root=uczelnia.pbn_api_root, pbn_uid_id=pbn_uid
    )
