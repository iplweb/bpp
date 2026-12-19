import json
import re
from urllib.parse import urlencode

from django import template
from django.urls import NoReverseMatch, reverse
from django.utils.html import conditional_escape
from django.utils.safestring import mark_safe
from django.utils.translation import gettext as _

register = template.Library()


@register.filter(name="pretty_json")
def pretty_json(value):
    """Formatuj wartość jako czytelny JSON string."""
    try:
        return json.dumps(
            value,
            indent=2,
            ensure_ascii=False,
            sort_keys=True,
        )
    except (TypeError, ValueError):
        return str(value)


#: Tekst w polskim cudzysłowie „…” — w komunikatach o błędach importu tak
#: oznaczamy identyfikator wpisany przez redaktora (DOI, PBN UID).
_CUDZYSLOW_RE = re.compile(r"„([^„”]{1,300})”")


@register.filter(name="wyroznij_identyfikatory")
def wyroznij_identyfikatory(value):
    """Pokaż identyfikatory z komunikatu „…” stałą czcionką na szarym tle,
    żeby było widać każdy znak (np. kropkę na końcu DOI)."""
    tekst = conditional_escape(value or "")
    # xss-ok: tekst po conditional_escape(), regex dokleja stały znacznik
    return mark_safe(_CUDZYSLOW_RE.sub(r'<code class="identyfikator">\1</code>', tekst))


@register.filter(name="admin_change_url")
def admin_change_url(obj):
    """Zwróć URL strony edycji obiektu w module redagowania (admin).

    Działa dla dowolnego modelu — nazwa route'u budowana jest z
    ``app_label``/``model_name`` samego obiektu, więc jedno wywołanie
    obsługuje np. i ``Wydawnictwo_Ciagle``, i ``Wydawnictwo_Zwarte``.
    Gdy obiekt nie ma pk albo nie jest zarejestrowany w adminie —
    zwraca pusty string (link się nie pojawi).
    """
    if obj is None or getattr(obj, "pk", None) is None:
        return ""
    meta = obj._meta
    try:
        return reverse(
            f"admin:{meta.app_label}_{meta.model_name}_change",
            args=(obj.pk,),
        )
    except NoReverseMatch:
        return ""


@register.filter(name="dyscyplina_do_przypisania")
def dyscyplina_do_przypisania(author, session):
    """FD#620: czy wybrana dyscyplina zostanie przypisana autorowi na rok
    pracy przy tworzeniu rekordu (autor nie ma przypisania na ten rok) —
    te same warunki, co ``przypisz_brakujace_dyscypliny``.

    Autorów z przypisaniem na rok liczymy raz na sesję (atrybut obiektu
    sesji żyje przez jedno renderowanie) — bez zapytania na każdy wiersz."""
    from bpp.models import Autor_Dyscyplina
    from importer_publikacji.models import ImportedAuthor

    if (
        not author.matched_autor_id
        or not author.matched_jednostka_id
        or not author.matched_dyscyplina_id
        or author.match_status == ImportedAuthor.MatchStatus.UNMATCHED
    ):
        return False
    rok = (session.normalized_data or {}).get("year")
    if not rok:
        return False
    z_przypisaniem = getattr(session, "_fd620_autorzy_z_przypisaniem", None)
    if z_przypisaniem is None:
        z_przypisaniem = set(
            Autor_Dyscyplina.all_objects.filter(
                rok=rok,
                autor_id__in=session.authors.exclude(matched_autor=None).values(
                    "matched_autor_id"
                ),
            ).values_list("autor_id", flat=True)
        )
        session._fd620_autorzy_z_przypisaniem = z_przypisaniem
    return author.matched_autor_id not in z_przypisaniem


@register.filter(name="dopisywanie_dozwolone")
def dopisywanie_dozwolone(author, session):
    """Czy uczelnia autora pozwala importerowi dopisać mu brakującą
    dyscyplinę na rok pracy (``Uczelnia.dopisuj_dyscypliny_w_imporcie_prac``)."""
    from importer_publikacji.dyscypliny import dopisywanie_dozwolone_dla

    return dopisywanie_dozwolone_dla(session, author)


@register.filter(name="podstawa_dopasowania")
def podstawa_dopasowania(author):
    """FD#512: po czym importer rozpoznał autora — identyfikator osoby
    w PBN, ORCID czy imię i nazwisko.

    Liczone z bieżącego stanu wiersza: dostawca podał identyfikator i ten
    sam ma dopasowany autor BPP. Dla wyboru ręcznego i braku dopasowania
    — pusty tekst (podstawą jest decyzja redaktora)."""
    from importer_publikacji.models import ImportedAuthor

    autor = author.matched_autor
    if autor is None or author.match_status not in (
        ImportedAuthor.MatchStatus.AUTO_EXACT,
        ImportedAuthor.MatchStatus.AUTO_LOOSE,
    ):
        return ""
    if author.pbn_uid and autor.pbn_uid_id == author.pbn_uid:
        return _("po identyfikatorze PBN")
    if author.orcid and (autor.orcid or "").strip().upper() == author.orcid.upper():
        return _("po ORCID")
    return _("po imieniu i nazwisku")


@register.filter(name="tytul_w_zrodle")
def tytul_w_zrodle(wpis, session):
    """FD#512: tytuł pracy w drugim źródle (``zrodla.tytul_w_zrodle``)."""
    from importer_publikacji.zrodla import tytul_w_zrodle as tytul

    return tytul(session, wpis)


@register.filter(name="inny_pbn_uid")
def filtr_inny_pbn_uid(author):
    """FD#512: ``"bez_zgody"`` / ``"zgoda"``, gdy dopasowany autor ma inny PBN
    UID niż osoba w danych pracy; inaczej pusty tekst."""
    from importer_publikacji.inny_pbn_uid import inny_pbn_uid, jest_zgoda

    autor = author.matched_autor
    if not inny_pbn_uid(author, autor):
        return ""
    return "zgoda" if jest_zgoda(author, autor) else "bez_zgody"


@register.filter(name="imiennicy_z_innym_pbn_uid")
def imiennicy_z_innym_pbn_uid(author):
    from importer_publikacji.inny_pbn_uid import imiennicy

    return imiennicy(author)


@register.filter(name="url_osoby_w_pbn")
def url_osoby_w_pbn(author, session):
    from importer_publikacji.inny_pbn_uid import url_osoby_w_pbn as url

    return url(session, author.pbn_uid)


@register.filter(name="osoba_z_pbn_bez_pary")
def osoba_z_pbn_bez_pary(author, session):
    """FD#512: jedyna osoba z PBN, która została bez pary, gdy bez pary jest
    też tylko ten wiersz (``zrodla.pozostale_osoby_z_pbn``) albo ``None``.

    Liczone raz na renderowanie (atrybut obiektu sesji)."""
    from importer_publikacji.zrodla import pozostale_osoby_z_pbn

    osoby = getattr(session, "_fd512_osoby_bez_pary", None)
    if osoby is None:
        osoby = pozostale_osoby_z_pbn(session)
        session._fd512_osoby_bez_pary = osoby
    return osoby.get(author.pk)


@register.filter(name="uwaga_o_dyscyplinie")
def uwaga_o_dyscyplinie(author, session):
    """FD#512: rozbieżność między dyscypliną z oświadczenia w PBN a dyscypliną
    ze zgłoszenia publikacji albo przypisaniem autora na rok pracy
    (``zrodla.uwagi_o_dyscyplinach``); ``None``, gdy wszystko się zgadza.

    Uwagi całej sesji liczymy raz na renderowanie (atrybut obiektu sesji)."""
    from importer_publikacji.zrodla import uwagi_o_dyscyplinach

    uwagi = getattr(session, "_fd512_uwagi_o_dyscyplinach", None)
    if uwagi is None:
        uwagi = uwagi_o_dyscyplinach(session)
        session._fd512_uwagi_o_dyscyplinach = uwagi
    return uwagi.get(author.pk)


@register.filter(name="rekord_z_odpowiednikiem_pbn")
def rekord_z_odpowiednikiem_pbn(session):
    """FD#512: rekord BPP, który ma już odpowiednik w PBN wybrany w tej
    sesji — albo ``None``. Pole jest unikalne, więc utworzony rekord nie
    zostałby powiązany (``_link_pbn_uid`` pomija powiązanie); redaktor ma
    to zobaczyć przed utworzeniem. Rekord utworzony przez tę sesję nie jest
    „cudzy”. Wynik liczymy raz na renderowanie."""
    from importer_publikacji.views.pbn_check import (
        rekord_z_odpowiednikiem_pbn as rekord_bpp,
    )

    if not hasattr(session, "matched_data"):
        # Szablon wyrenderowany bez obiektu sesji (np. test samego szablonu).
        return None
    if hasattr(session, "_fd512_zajety_odpowiednik"):
        return session._fd512_zajety_odpowiednik

    # Ta sama reguła, co przy zapisie (``_link_pbn_uid``). Rekord utworzony
    # przez tę sesję nie jest „cudzy”.
    zajety = rekord_bpp((session.matched_data or {}).get("pbn_mongo_id"))
    if (
        zajety is not None
        and session.created_record_id == zajety.pk
        and session.created_record_content_type is not None
        and session.created_record_content_type.model_class() is type(zajety)
    ):
        zajety = None
    session._fd512_zajety_odpowiednik = zajety
    return zajety


@register.simple_tag(takes_context=True)
def jest_zdublowany(context, author):
    """BPP-3V: czy wiersz to ta sama osoba z tym samym typem co inny wiersz.

    Tabela kroku „Autorzy” podaje zbiór w kontekście (``zdublowani_pk``,
    jedno zapytanie na całą listę); wiersz odświeżany pojedynczo liczy go sam.
    """
    zdublowani = context.get("zdublowani_pk")
    if zdublowani is None:
        from importer_publikacji.views.publikacja import pk_zdublowanych_autorow

        zdublowani = pk_zdublowanych_autorow(author.session)
    return author.pk in zdublowani


@register.filter
def mozna_ustawic_orcid(author):
    """Czy pokazać przy wierszu przycisk „ORCID” (BPP-3V: nie, gdy ORCID
    ma w BPP ktoś inny albo źródło dało go kilku osobom)."""
    from importer_publikacji.views.authors import mozna_ustawic_orcid as warunek

    return warunek(author)


@register.simple_tag
def kroki_importu(session, biezacy, htmx=True):
    """Zakładki kroków kreatora i adresy „Wstecz”/„Dalej” dla ekranu
    ``biezacy`` (patrz :func:`importer_publikacji.kroki.kroki_importu`)."""
    from ..kroki import kroki_importu as _kroki_importu
    from ..models import ImportSession

    if session is not None and not isinstance(session, ImportSession):
        # Szablon renderowany bez prawdziwej sesji (np. testy szablonów
        # z atrapą) — bez zakładek i bez adresów kroków.
        return {
            "biezacy": biezacy,
            "zakladki": [],
            "wstecz_url": None,
            "dalej_url": None,
            "dalej_htmx": True,
            "tylko_do_odczytu": False,
            "htmx": htmx,
        }
    return _kroki_importu(session, biezacy, htmx=htmx)


@register.simple_tag
def kroki_zadania(session):
    """Zakładki dla strony statusu zadania (pobieranie albo tworzenie pracy):
    bieżący etap to „Pobranie” albo „Tworzenie pracy”, linki bez HTMX."""
    from ..kroki import _tworzenie_pracy

    etap = "tworzenie" if _tworzenie_pracy(session) else "dane"
    return kroki_importu(session, etap, htmx=False)


@register.simple_tag(takes_context=True)
def pozycje_importera_dla_admina(context):
    """Pozycje rozwijanego menu przy przycisku „Dodaj …” na liście wydawnictw
    w adminie: każdy kafelek strony głównej importera publikacji, w tej samej
    kolejności, plus „Import wielu DOI”. Pusta lista, gdy użytkownik nie ma
    dostępu do importera — wtedy zostaje zwykły przycisk „Dodaj”."""
    from importer_publikacji.permissions import moze_uzywac_importera
    from importer_publikacji.providers import get_providers_metadata

    request = context.get("request")
    if request is None or not moze_uzywac_importera(request.user):
        return []

    index = reverse("importer_publikacji:index")
    pozycje = [
        {
            "provider": p["name"],
            "tytul": p["choice_label"],
            "opis": p["landing_caption"],
            "url": index + "?" + urlencode({"provider": p["name"]}),
        }
        for p in get_providers_metadata().values()
    ]
    pozycje.append(
        {
            "provider": "",
            "tytul": "Import wielu DOI",
            "opis": "Wklej listę numerów DOI — dane pobiorą się w tle.",
            "url": reverse("importer_publikacji:wiele-doi"),
        }
    )
    return pozycje
