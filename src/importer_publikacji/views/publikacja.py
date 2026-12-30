"""Tworzenie rekordu publikacji w BPP na podstawie zatwierdzonej sesji.

Wywoływane z ``CreateView.post`` po przejściu wszystkich kroków wizarda.
Atomic: cały proces (publikacja + autorzy + streszczenia + linkowanie PBN)
w jednej transakcji.
"""

import logging
from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from bpp import const
from bpp.models import (
    Jednostka,
    ModelZOplataZaPublikacje,
    Patent,
    Rodzaj_Prawa_Patentowego,
    Status_Korekty,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Zwarte,
)
from crossref_bpp.core import Komparator

from .. import openaccess_pbn
from ..dyscypliny import przypisz_brakujace_dyscypliny, waliduj_dyscypliny_sesji
from ..historia import komunikat_utworzenia, zapisz_utworzenie, zapisz_zmiane
from ..inny_pbn_uid import waliduj_pbn_uid_sesji
from ..models import ImportedAuthor, ImportSession
from ..providers.crossref import jest_licencja_cc
from .helpers import _detect_language
from .pbn_check import _link_pbn_uid

logger = logging.getLogger(__name__)


def _build_abstracts_list(result):
    """Zbuduj listę streszczeń z FetchedPublication.

    Priorytet:
    1. extra["abstracts"] (z body HTML, WWW provider)
    2. result.abstract (z meta tagów / API)
    """
    abstracts = result.extra.get("abstracts")
    if abstracts:
        return abstracts
    if result.abstract:
        return [{"text": result.abstract, "language": None}]
    return []


def _resolve_jezyk(language_code):
    """Znajdź obiekt Jezyk po kodzie języka z CrossRef albo z autodetekcji.

    Cała logika (``skrot_crossref``, potem ``kod_bcp47``, region pomijany,
    widoczne języki pierwsze) mieszka w ``Jezyk.dla_kodu`` — tej samej
    funkcji używa ``Komparator.porownaj_language`` (FD#513).
    """
    from bpp.models import Jezyk

    return Jezyk.dla_kodu(language_code)


def _create_streszczenia(session, record):
    """Utwórz rekordy streszczeń dla publikacji."""
    nd = session.normalized_data
    abstracts = nd.get("abstracts", [])

    # Fallback: pojedynczy abstract z normalized_data
    if not abstracts and nd.get("abstract"):
        abstracts = [{"text": nd["abstract"], "language": None}]

    for abstract in abstracts:
        text = abstract.get("text", "").strip()
        if not text:
            continue

        lang_code = abstract.get("language")
        if not lang_code:
            lang_code = _detect_language(text)

        jezyk = _resolve_jezyk(lang_code)

        record.streszczenia.create(
            streszczenie=text,
            jezyk_streszczenia=jezyk,
        )


def _oplaty_ze_zgloszenia(session, user=None):
    """Publication-fee declaration from the submission bound to the session.

    In the "Zgłoś publikację" form the author declares whether the work was
    cost-free, which funds paid for it and the gross amount
    (``ModelZOplataZaPublikacje``). Data providers (CrossRef, PBN, BibTeX...)
    do not carry this information, so the submission is its only source
    during an import -- without copying it the declaration was lost
    (FD#453).

    Only the submission explicitly bound to the session is used (FD#443:
    the "Użyj importera" button or auto-binding by DOI) -- the same one the
    import marks as imported. The title heuristic
    (``_find_matching_zgloszenie``) could attach someone else's financial
    declaration, which the operator never sees in the wizard.

    Returns a ``{field: value}`` dict (empty when there is nothing to copy).
    """
    from ..zgloszenia import moze_czytac_zgloszenia

    if not session.zgloszenie_id:
        return {}

    # Dane zgłoszenia czyta tylko osoba z prawem do zgłoszeń.
    if not moze_czytac_zgloszenia(user if user is not None else session.created_by):
        return {}

    # FK access goes through ``_base_manager``, which keeps soft-deleted rows.
    zgloszenie = session.zgloszenie
    if zgloszenie.deleted_at is not None:
        return {}

    return {
        field.name: getattr(zgloszenie, field.name)
        for field in ModelZOplataZaPublikacje._meta.fields
    }


def _create_wydawnictwo_ciagle(session, common_fields, normalized_data):
    """Utwórz Wydawnictwo_Ciagle."""
    common_fields["zrodlo"] = session.zrodlo
    common_fields["nr_zeszytu"] = normalized_data.get("issue") or ""
    return Wydawnictwo_Ciagle.objects.create(**common_fields)


def _create_wydawnictwo_zwarte(session, common_fields, normalized_data):
    """Utwórz Wydawnictwo_Zwarte."""
    common_fields["wydawca"] = session.wydawca
    common_fields["wydawca_opis"] = session.matched_data.get("wydawca_opis", "")
    common_fields["isbn"] = normalized_data.get("isbn") or ""
    common_fields["e_isbn"] = normalized_data.get("e_isbn") or ""

    # Wydawnictwo nadrzędne (dla rozdziałów)
    if session.wydawnictwo_nadrzedne_id:
        common_fields["wydawnictwo_nadrzedne"] = session.wydawnictwo_nadrzedne
    if session.wydawnictwo_nadrzedne_w_pbn_id:
        common_fields["wydawnictwo_nadrzedne_w_pbn"] = (
            session.wydawnictwo_nadrzedne_w_pbn
        )

    issue = normalized_data.get("issue")
    if issue:
        existing = common_fields.get("szczegoly", "")
        prefix = f"{existing}, " if existing else ""
        common_fields["szczegoly"] = f"{prefix}nr zeszytu: {issue}"

    publisher_loc = session.raw_data.get("publisher-location", "")
    year = normalized_data.get("year", "")
    if publisher_loc:
        common_fields["miejsce_i_rok"] = f"{publisher_loc} {year}"

    return Wydawnictwo_Zwarte.objects.create(**common_fields)


def _parse_iso_date(value):
    """Sparsuj datę ISO (YYYY-MM-DD) z ``normalized_data`` na ``date``.

    Wartości patentowe (``filing_date``/``grant_date``) trzymane są jako
    zwykłe stringi w JSON-owym ``normalized_data`` — pola modelu
    (``data_zgloszenia``/``data_decyzji``) to prawdziwe ``DateField``.
    """
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _resolve_rodzaj_prawa(patent_type):
    """Dopasuj ``Rodzaj_Prawa_Patentowego`` po nazwie z pola BibTeX ``type``.

    Best-effort (dopasowanie dokładne, bez rozróżniania wielkości liter) —
    źródło BibTeX nie ma ustandaryzowanego słownika wartości. Brak
    dopasowania → ``None``, operator uzupełnia ręcznie w wizardzie
    (decyzja produktowa z handoffu Track B).
    """
    if not patent_type:
        return None
    return Rodzaj_Prawa_Patentowego.objects.filter(nazwa__iexact=patent_type).first()


def _create_patent(session, common_fields, normalized_data):
    """Utwórz ``bpp.Patent``.

    ``Patent`` odstaje od ``Wydawnictwo_Ciagle``/``Wydawnictwo_Zwarte``:
    nie ma ``typ_kbn`` (brak ``ModelTypowany``) i jego
    ``charakter_formalny``/``jezyk`` to zahardkodowane ``@cached_property``
    (nie pola modelu) — przekazanie ich (albo ``doi``/``issn``/``e_issn``,
    których Patent też nie ma) do ``Patent.objects.create(**common_fields)``
    rzuciłoby ``TypeError`` ("unexpected keyword argument"). Odfiltrowujemy
    je z ``common_fields`` zbudowanych przez ``_create_publication`` dla
    ścieżki Wydawnictwo_*, zamiast duplikować całą resztę pól wspólnych.
    """
    patent_fields = dict(common_fields)
    # ``tytul`` (drugi tytuł, z original_title) — Patent jest jedno-tytułowy,
    # nie ma tego pola; przekazanie rzuciłoby TypeError. Reszta: Patent nie ma
    # typ_kbn/charakter_formalny/jezyk/doi/issn/e_issn (patrz docstring).
    for key in (
        "typ_kbn",
        "charakter_formalny",
        "jezyk",
        "doi",
        "issn",
        "e_issn",
        "tytul",
        "pubmed_id",
        "pmc_id",
    ):
        patent_fields.pop(key, None)

    patent_fields["numer_zgloszenia"] = normalized_data.get("patent_number") or ""
    patent_fields["data_zgloszenia"] = _parse_iso_date(
        normalized_data.get("filing_date")
    )
    patent_fields["numer_prawa_wylacznego"] = (
        normalized_data.get("patent_grant_number") or ""
    )
    patent_fields["data_decyzji"] = _parse_iso_date(normalized_data.get("grant_date"))
    patent_fields["rodzaj_prawa"] = _resolve_rodzaj_prawa_dla_patentu(normalized_data)
    patent_fields["wdrozenie"] = normalized_data.get("wdrozenie")
    wydzial_id = normalized_data.get("wydzial_id")
    if wydzial_id:
        patent_fields["wydzial"] = Jednostka.objects.filter(pk=wydzial_id).first()

    # Zgłaszający / uprawniony trafia do pola ``uprawnieni`` (FD#449).
    # Model nie ma pola na kraj ochrony — ten zapisujemy jako tekst
    # informacyjny (``informacje``), żeby dane ze źródła nie zniknęły po cichu
    # (analogiczny kompromis do własnego eksportu, bpp/export/bibtex.py).
    patent_fields["uprawnieni"] = normalized_data.get("patent_holder") or ""
    kraj = normalized_data.get("jurisdiction")
    if kraj:
        existing = patent_fields.get("informacje", "")
        prefix = f"{existing}\n" if existing else ""
        patent_fields["informacje"] = f"{prefix}Kraj: {kraj}"

    return Patent.objects.create(**patent_fields)


def _resolve_rodzaj_prawa_dla_patentu(normalized_data):
    """Rozwiąż ``rodzaj_prawa`` dla tworzonego patentu.

    Jawny wybór operatora (``rodzaj_prawa_id``, ustawiany przez Verify) ma
    pierwszeństwo — nawet ``None`` (operator świadomie wyczyścił) jest
    respektowane. Best-effort po nazwie (``patent_type``) stosuje się TYLKO
    gdy klucz ``rodzaj_prawa_id`` jest nieobecny (ścieżka programistyczna /
    back-compat sprzed UI patentów) — inaczej wyczyszczone pole zostałoby
    wskrzeszone z danych BibTeX.
    """
    if "rodzaj_prawa_id" in normalized_data:
        rp_id = normalized_data.get("rodzaj_prawa_id")
        if not rp_id:
            return None
        return Rodzaj_Prawa_Patentowego.objects.filter(pk=rp_id).first()
    return _resolve_rodzaj_prawa(normalized_data.get("patent_type"))


#: Rola importowanego autora (typ_ogolny) → kanoniczny skrot Typ_Odpowiedzialnosci.
SKROT_DLA_TYPU = {const.TO_AUTOR: "aut.", const.TO_REDAKTOR: "red."}

#: Klucz w ``ImportSession.matched_data`` z ostrzeżeniami o pozycjach listy
#: autorów pominiętych przy tworzeniu rekordu (BPP-3V), pokazywanymi na
#: ekranie „Publikacja utworzona”.
KLUCZ_POMINIETYCH_AUTOROW = "pominieci_autorzy"


def _skrot_typu(imported_author):
    return SKROT_DLA_TYPU.get(imported_author.typ_ogolny, "aut.")


def zdublowani_autorzy(session):
    """BPP-3V: pozycje listy autorów dopasowane do tej samej osoby z tym samym
    typem odpowiedzialności.

    Rekord przyjmuje daną osobę z danym typem tylko raz (``dodaj_autora``
    rzuca ``ValidationError``), więc takiej listy nie da się zapisać. Zdarza
    się przy zdublowanym autorze w metadanych źródła albo gdy redaktor
    przypisał tę samą osobę dwóm pozycjom. Zwraca listę grup (lista
    ``ImportedAuthor`` w kolejności listy, każda co najmniej z dwóch pozycji);
    pusta lista == brak problemu.
    """
    grupy = {}
    authors = (
        session.authors.exclude(match_status=ImportedAuthor.MatchStatus.UNMATCHED)
        .filter(matched_autor__isnull=False)
        .select_related("matched_autor")
        .order_by("order")
    )
    for imported_author in authors:
        klucz = (imported_author.matched_autor_id, _skrot_typu(imported_author))
        grupy.setdefault(klucz, []).append(imported_author)
    return [grupa for grupa in grupy.values() if len(grupa) > 1]


def pk_zdublowanych_autorow(session):
    """Klucze wierszy z ``zdublowani_autorzy`` — do oznaczenia ich w tabeli."""
    return {ia.pk for grupa in zdublowani_autorzy(session) for ia in grupa}


def komunikat_zdublowanych_autorow(grupy):
    """Komunikat dla redaktora: kto i na których pozycjach listy (numeracja
    jak w kolumnie „#” kroku „Autorzy”)."""
    opisy = []
    for grupa in grupy:
        pozycje = [str(ia.order + 1) for ia in grupa]
        lista = _("%(poczatek)s i %(ostatnia)s") % {
            "poczatek": ", ".join(pozycje[:-1]),
            "ostatnia": pozycje[-1],
        }
        opisy.append(
            _("%(autor)s (%(typ)s) — pozycje %(lista)s")
            % {
                "autor": grupa[0].matched_autor,
                "typ": _skrot_typu(grupa[0]),
                "lista": lista,
            }
        )
    return _(
        "Ta sama osoba jest przypisana do kilku pozycji listy autorów z tym "
        "samym typem odpowiedzialności: %(opisy)s. Dopasuj zbędną "
        "pozycję do właściwej osoby, zmień jej typ na redaktora albo usuń ją "
        "z listy w kroku „Autorzy”."
    ) % {"opisy": "; ".join(opisy)}


def waliduj_zdublowanych_autorow_sesji(session):
    """Guard BPP-3V: rzuca ``ValidationError``, gdy ta sama osoba jest
    przypisana do kilku pozycji listy z tym samym typem odpowiedzialności.

    Wołany w kroku „Autorzy” (``AuthorsConfirmView``) i przed
    zleceniem utworzenia pracy (``CreateView.post``)."""
    grupy = zdublowani_autorzy(session)
    if grupy:
        raise ValidationError(komunikat_zdublowanych_autorow(grupy))


def autorzy_bez_jednostki(session):
    """FD#749: pozycje listy dopasowane do osoby w BPP, ale bez jednostki.

    Rekord przyjmuje autora tylko z jednostką, więc taka pozycja nie trafiłaby
    do utworzonej pracy. Zwraca listę ``ImportedAuthor`` w kolejności listy;
    pusta == brak problemu.
    """
    return list(
        session.authors.exclude(match_status=ImportedAuthor.MatchStatus.UNMATCHED)
        .filter(matched_autor__isnull=False, matched_jednostka__isnull=True)
        .select_related("matched_autor")
        .order_by("order")
    )


def komunikat_autorow_bez_jednostki(wiersze):
    """Komunikat dla redaktora: kto i na której pozycji listy (numeracja jak
    w kolumnie „#” kroku „Autorzy”)."""
    opisy = [
        _("%(autor)s (pozycja %(pozycja)s)")
        % {"autor": ia.matched_autor, "pozycja": ia.order + 1}
        for ia in wiersze
    ]
    return _(
        "Autorzy bez jednostki: %(opisy)s. Autor bez jednostki nie trafiłby "
        "do utworzonej pracy. Wskaż jednostkę przyciskiem „Edytuj” w kroku "
        "„Autorzy” (autorowi spoza uczelni — jednostkę obcą) albo usuń "
        "tę pozycję z listy."
    ) % {"opisy": ", ".join(opisy)}


def waliduj_jednostki_sesji(session):
    """Guard FD#749: rzuca ``ValidationError``, gdy dopasowany autor nie ma
    jednostki — zamiast tworzyć pracę bez niego.

    Wołany w kroku „Autorzy” (``AuthorsConfirmView``), przed zleceniem
    utworzenia pracy (``CreateView.post``) i na początku
    ``_create_publication`` (ponowienia, sesje zatwierdzone wcześniej)."""
    wiersze = autorzy_bez_jednostki(session)
    if wiersze:
        raise ValidationError(komunikat_autorow_bez_jednostki(wiersze))


def _add_authors_to_record(session, record, uczelnia=None):
    """Dodaj dopasowanych autorów do rekordu.

    Zwraca listę ostrzeżeń o pominiętych pozycjach (pusta == wszyscy dodani).
    BPP-3V: pozycja z osobą i typem odpowiedzialności, które już są w rekordzie,
    jest pomijana (zostaje pierwsza pozycja) — zamiast wywracać tworzenie
    całej pracy błędem walidacji z ``dodaj_autora``. Krok „Autorzy”
    i „Utwórz” nie przepuszczają takiej listy
    (``waliduj_zdublowanych_autorow_sesji``); to bezpiecznik dla sesji
    zatwierdzonych wcześniej, ponowień i wywołań programistycznych.
    """
    authors = (
        session.authors.exclude(match_status=(ImportedAuthor.MatchStatus.UNMATCHED))
        .select_related(
            "matched_autor",
            "matched_jednostka",
            "matched_dyscyplina",
        )
        .order_by("order")
    )

    if uczelnia is None:
        # Uczelnia sesji (multi-hosted) — obca_jednostka jest per-uczelnia.
        uczelnia = session.uczelnia
    obca = uczelnia.obca_jednostka if uczelnia else None

    dodani = {}
    pominieci = []
    for imported_author in authors:
        if not imported_author.matched_autor or not imported_author.matched_jednostka:
            continue

        # `zapisany_jako` może być nadpisane przez użytkownika w modalu
        # edycji autora; fallback dla rekordów sprzed dodania pola.
        zapisany_jako = (
            imported_author.zapisany_jako.strip()
            or (f"{imported_author.family_name} {imported_author.given_name}").strip()
        )

        skrot = _skrot_typu(imported_author)
        klucz = (imported_author.matched_autor_id, skrot)
        if klucz in dodani:
            komunikat = (
                f"Pominięto „{zapisany_jako}” (pozycja {imported_author.order + 1} "
                f"listy autorów): {imported_author.matched_autor} ({skrot}) jest "
                f"już w rekordzie z pozycji {dodani[klucz] + 1}."
            )
            logger.warning(
                "Sesja importu %s: %s",
                session.pk,
                komunikat,
            )
            pominieci.append(komunikat)
            continue
        dodani[klucz] = imported_author.order

        jest_obca = obca and imported_author.matched_jednostka == obca
        afiliuje = not jest_obca

        record.dodaj_autora(
            autor=imported_author.matched_autor,
            jednostka=(imported_author.matched_jednostka),
            zapisany_jako=zapisany_jako,
            typ_odpowiedzialnosci_skrot=skrot,
            dyscyplina_naukowa=(imported_author.matched_dyscyplina),
            afiliuje=afiliuje,
        )
    return pominieci


def _zapisz_pominietych_autorow(session, pominieci):
    """BPP-3V: ślad pozycji pominiętych przez ``_add_authors_to_record`` na
    ekranie „Publikacja utworzona” (ponowienie nadpisuje poprzednią próbę)."""
    if pominieci or KLUCZ_POMINIETYCH_AUTOROW in session.matched_data:
        session.matched_data[KLUCZ_POMINIETYCH_AUTOROW] = pominieci
        session.save(update_fields=["matched_data"])


def _autorzy_bez_prawa_afiliacji(session, uczelnia=None):
    """Dopasowani autorzy sesji, którzy przy tworzeniu pracy afiliowaliby
    (``afiliuje=True``) do jednostki nieprzyjmującej afiliacji.

    Zwraca listę ``ImportedAuthor`` (pusta == brak problemów). Logika afiliacji
    (jednostka obca → ``afiliuje=False``) jest lustrem
    ``_add_authors_to_record``, żeby pre-check zgadzał się z faktycznym
    zapisem. Respektuje ``BPP_WALIDUJ_AFILIACJE_AUTOROW`` — gdy walidacja jest
    globalnie wyłączona, zwraca pustą listę (tak jak ``_waliduj_afiliacje``).
    """
    from django.conf import settings

    if not getattr(settings, "BPP_WALIDUJ_AFILIACJE_AUTOROW", True):
        return []

    if uczelnia is None:
        uczelnia = session.uczelnia
    obca = uczelnia.obca_jednostka if uczelnia else None

    authors = (
        session.authors.exclude(match_status=ImportedAuthor.MatchStatus.UNMATCHED)
        .select_related(
            "matched_autor",
            "matched_jednostka",
            "matched_jednostka__rodzaj",
        )
        .order_by("order")
    )

    problemy = []
    for imported_author in authors:
        jednostka = imported_author.matched_jednostka
        if not imported_author.matched_autor or jednostka is None:
            continue
        jest_obca = bool(obca and jednostka == obca)
        afiliuje = not jest_obca
        if afiliuje and not jednostka.przyjmuje_afiliacje():
            problemy.append(imported_author)
    return problemy


def waliduj_afiliacje_sesji(session, uczelnia=None):
    """Guard afiliacji: rzuca ``ValidationError``, gdy któryś dopasowany autor
    afiliowałby do jednostki nieprzyjmującej afiliacji (rodzaj „Wydział" itp.).

    Wołany PRZED utworzeniem pracy — synchronicznie na etapie formularza UI
    (``CreateView.post``, żeby user dostał komunikat i poprawił dopasowanie)
    oraz jako twardy guard na początku ``_create_publication`` (pokrywa też
    ścieżkę retry i wywołania programistyczne).
    """
    problemy = _autorzy_bez_prawa_afiliacji(session, uczelnia)
    if not problemy:
        return
    linie = "; ".join(
        f"{ia.matched_autor} → „{ia.matched_jednostka}”" for ia in problemy
    )
    if uczelnia is None:
        uczelnia = session.uczelnia
    cudze_obce = [
        ia
        for ia in problemy
        if ia.matched_jednostka.skupia_pracownikow is False
        and uczelnia is not None
        and ia.matched_jednostka.uczelnia_id != uczelnia.pk
    ]
    if cudze_obce and len(cudze_obce) == len(problemy) and uczelnia.obca_jednostka:
        raise ValidationError(
            _(
                "Nie można utworzyć pracy — część autorów ma jednostkę obcą "
                "innej uczelni, a praca powstaje w uczelni %(uczelnia)s: "
                "%(linie)s. Zmień im jednostkę na jednostkę obcą tej uczelni "
                "(„%(obca)s”) przyciskiem „Edytuj”."
            )
            % {
                "uczelnia": uczelnia,
                "linie": linie,
                "obca": uczelnia.obca_jednostka,
            }
        )
    raise ValidationError(
        _(
            "Nie można utworzyć pracy — część autorów jest przypisana "
            "z afiliacją do jednostki, która nie przyjmuje afiliacji (np. "
            "wydział). Zmień jednostkę tych autorów na przyjmującą afiliację "
            "albo dopasuj ich do jednostki obcej: %(linie)s."
        )
        % {"linie": linie}
    )


def _pokaz_uzyty_jezyk(session, user):
    """Ukryty język, który redaktor zostawił w kroku weryfikacji, jest teraz
    używany — wraca na listy wyboru, ze śladem w „Historii”, o ile pozwala na to
    ustawienie uczelni (FD#513)."""
    if session.jezyk_id and session.jezyk.pokaz_bo_uzyty(session.uczelnia):
        zapisz_zmiane(
            user,
            session.jezyk,
            "Pokazano ukryty język — użyto go w rekordzie dodanym importerem",
        )


def _zapisz_slowa_kluczowe(session, record):
    """Zapisz słowa kluczowe: angielskie i pozostałe w osobnych polach.

    Słowa kluczowe to tagi — można je dodać dopiero do istniejącego rekordu
    (podane w ``objects.create`` były po cichu pomijane). Gdy źródło nie
    podaje języka słowa, decyduje język pracy.
    """
    from pbn_integrator.importer.helpers import (
        _dopisz_do_adnotacji,
        przetworz_slowa_kluczowe,
    )

    dane = session.normalized_data
    jezyki = dane.get("keyword_languages") or {}
    # Kod zależy od słownika uczelni: BCP 47 („en”) albo z PBN („eng”).
    praca_po_angielsku = session.jezyk is not None and session.jezyk in (
        _resolve_jezyk("en"),
        _resolve_jezyk("eng"),
    )

    angielskie, pozostale = [], []
    for slowo in dict.fromkeys(str(s).strip() for s in dane.get("keywords") or []):
        if not slowo:
            continue
        jezyk = jezyki.get(slowo)
        po_angielsku = jezyk in ("eng", "en") if jezyk else praca_po_angielsku
        (angielskie if po_angielsku else pozostale).append(slowo)

    przetworz_slowa_kluczowe(pozostale, None, record)

    limit = record._meta.get_field("slowa_kluczowe_eng").base_field.max_length
    za_dlugie = [s for s in angielskie if len(s) > limit]
    if za_dlugie:
        _dopisz_do_adnotacji(record, "tagsTooLong", za_dlugie)
    if angielskie:
        record.slowa_kluczowe_eng = [s for s in angielskie if len(s) <= limit]
        record.save(update_fields=["slowa_kluczowe_eng", "adnotacje"])


def licencja_z_adresu(url):
    """Licencja z BPP dla adresu licencji albo ``None``, gdy nieznana."""
    if not url:
        return None
    return Komparator.porownaj_license({"URL": url}).rekord_po_stronie_bpp


def _zapisz_licencje(session, record):
    """Licencja i — dla danych z PBN — pozostałe pola Open Access (FD#722)."""
    if isinstance(record, Patent):
        return  # patent nie ma pól Open Access
    pola = openaccess_pbn.pola_rekordu(
        type(record), session.normalized_data.get(openaccess_pbn.KLUCZ)
    )
    licencja = licencja_z_adresu(session.normalized_data.get("license_url"))
    if licencja is not None:
        pola["openaccess_licencja"] = licencja
    if not pola:
        return
    for nazwa, wartosc in pola.items():
        setattr(record, nazwa, wartosc)
    record.save(update_fields=sorted(pola))


def _pola_dostepu_dnia(normalized_data):
    """Data utworzenia rekordu w CrossRef → „Dostęp dnia” (FD#638).

    Licencja Creative Commons → wolny dostęp, każda inna (albo brak) →
    płatny. Zwraca ``{pole: data}`` albo pusty słownik.
    """
    dostep_dnia = _parse_iso_date(normalized_data.get("dostep_dnia"))
    if dostep_dnia is None:
        return {}
    if jest_licencja_cc(normalized_data.get("license_url")):
        return {"public_dostep_dnia": dostep_dnia}
    return {"dostep_dnia": dostep_dnia}


def _pola_pubmed(normalized_data):
    """PubMed ID i PMC ID (dostawca PubMed). Patent tych pól nie ma —
    ``_create_patent`` je odfiltrowuje."""
    pola = {}
    if normalized_data.get("pubmed_id"):
        pola["pubmed_id"] = int(normalized_data["pubmed_id"])
    if normalized_data.get("pmc_id"):
        pola["pmc_id"] = str(normalized_data["pmc_id"])[:32]
    return pola


def _zapisz_odpowiednik_dspace(session, record):
    """Zapisz ``Odpowiednik_DSpace`` rekordu z pewnego dopasowania po DOI
    (``matched_data[KLUCZ_DSPACE]``, patrz ``zrodla._dolacz_dspace``)."""
    import uuid

    from django.contrib.contenttypes.models import ContentType

    from dspace_api.models import SPOSOB_DOPASOWANIA, Odpowiednik_DSpace

    from ..zrodla import KLUCZ_DSPACE

    dane = (session.matched_data or {}).get(KLUCZ_DSPACE)
    if not dane or session.uczelnia_id is None:
        return None
    try:
        dspace_uuid = uuid.UUID(str(dane.get("uuid")))
    except ValueError:
        dspace_uuid = None  # repozytorium podało niepoprawny UUID — sam link
    odpowiednik, _ = Odpowiednik_DSpace.objects.get_or_create(
        content_type=ContentType.objects.get_for_model(record),
        object_id=record.pk,
        uczelnia_id=session.uczelnia_id,
        defaults={
            "handle": (dane.get("handle") or "")[:255],
            "dspace_uuid": dspace_uuid,
            "url": (dane.get("url") or "")[:1024],
            "sposob": SPOSOB_DOPASOWANIA.DOI,
        },
    )
    return odpowiednik


#: Klucz w ``ImportSession.matched_data`` z komunikatami o plikach
#: dołączonych do rekordu (pokazywanymi na ekranie „Publikacja utworzona”).
KLUCZ_PLIKOW = "pliki_repozytorium"


def _dolacz_pliki_pracy(session, record, user=None):
    """Skopiuj do rekordu plik PDF importu (źródło „Plik PDF”) oraz plik
    i załączniki zgłoszenia powiązanego z sesją — wspólnym helperem
    ``bpp.pliki_repozytorium`` (ten sam przy dodawaniu pracy ze zgłoszenia
    w redagowaniu).

    Pliki zgłoszenia kopiujemy tylko dla osoby z prawem do przyjmowania
    zgłoszeń (``user``, domyślnie twórca sesji) — jak w formularzu rekordu."""
    from bpp.pliki_repozytorium import dolacz_pliki_do_rekordu, pliki_zgloszenia

    from .. import pdf_storage
    from ..providers.pdf import NAZWA as NAZWA_PDF
    from ..zgloszenia import moze_przyjmowac_zgloszenia

    pliki = []
    if session.provider_name == NAZWA_PDF:
        pliki.append(
            (
                pdf_storage.sciezka_pdf(session.identifier),
                pdf_storage.nazwa_z_klucza(session.identifier),
            )
        )
    if session.zgloszenie_id and moze_przyjmowac_zgloszenia(
        user if user is not None else session.created_by
    ):
        pliki.extend(pliki_zgloszenia(session.zgloszenie))
    if not pliki:
        return None

    wynik = dolacz_pliki_do_rekordu(record, pliki)
    session.matched_data[KLUCZ_PLIKOW] = {
        "dolaczone": wynik.komunikat_o_dolaczonych(),
        "brakujace": wynik.komunikat_o_brakujacych(),
    }
    session.save(update_fields=["matched_data"])
    return wynik


# FD#700: rekord, autorzy i reszta zapisów w JEDNEJ transakcji. Bez niej
# każdy zapis commitował się osobno: przy błędzie zostawał rekord bez części
# autorów (a „Spróbuj ponownie” dokładał duplikat), a worker kolejki denorm
# przeliczał świeżo zatwierdzony rekord równolegle z dopisywaniem autorów —
# odwrotna kolejność blokad (advisory lock rekordu z triggera cache kontra
# wiersz ``denorm_dirtyinstance``) kończyła się deadlockiem przy każdym
# imporcie. W transakcji worker widzi rekord dopiero po commicie, w całości.
@transaction.atomic
def _create_publication(session, user=None):
    """Utwórz rekord publikacji na podstawie sesji.

    ``user`` — kto prowadzi import (autor wpisu w historii zmian rekordu,
    FD#441); domyślnie twórca sesji.
    """
    # FD#517: sesja dodająca autorów do istniejącego rekordu nigdy nie
    # tworzy nowego (np. ręcznie wpisany adres kroku „Utwórz”).
    from ..wzbogacanie.dodawanie_autorow import odmow_tworzenia_rekordu

    odmow_tworzenia_rekordu(session)

    # Twardy guard afiliacji — przed jakimkolwiek zapisem do bazy (transakcja
    # atomowa i tak by wycofała, ale tu odmawiamy zanim cokolwiek powstanie).
    waliduj_afiliacje_sesji(session)
    # FD#623: autor z przypisaniem na rok pracy do INNEJ dyscypliny niż
    # wybrana — czytelny komunikat zamiast błędu walidacji z ``dodaj_autora``.
    waliduj_dyscypliny_sesji(session)
    # FD#512: autor z innym PBN UID tylko za zgodą redaktora.
    waliduj_pbn_uid_sesji(session)
    # FD#749: dopasowany autor bez jednostki nie trafiłby do rekordu —
    # odmawiamy zamiast tworzyć pracę z niepełną listą autorów.
    waliduj_jednostki_sesji(session)

    normalized_data = session.normalized_data

    if not normalized_data.get("year"):
        raise ValidationError(
            _(
                "Brak roku publikacji w danych źródłowych — nie można utworzyć "
                "rekordu. Uzupełnij rok w źródle (BibTeX/CrossRef/PBN) "
                "i spróbuj ponownie."
            )
        )

    common_fields = {
        "tytul_oryginalny": normalized_data.get("title") or "",
        "rok": normalized_data.get("year"),
        "doi": normalized_data.get("doi"),  # DOI accepts null
        "tom": normalized_data.get("volume") or "",
        "strony": normalized_data.get("pages") or "",
        "www": normalized_data.get("url") or "",
        "issn": normalized_data.get("issn") or "",
        "e_issn": normalized_data.get("e_issn") or "",
        "adnotacje": (f"Dodano przez importer publikacji ({session.provider_name})"),
        "charakter_formalny": session.charakter_formalny,
        "jezyk": session.jezyk,
        "typ_kbn": session.typ_kbn,
        "status_korekty_id": (Status_Korekty.objects.first().pk),
    }

    # original-title z CrossRef → tytul (drugi tytuł)
    original_title = normalized_data.get("original_title")
    if original_title:
        common_fields["tytul"] = original_title

    common_fields.update(_pola_dostepu_dnia(normalized_data))

    common_fields.update(_pola_pubmed(normalized_data))

    # article-number z CrossRef → szczegoly
    article_number = normalized_data.get("article_number")
    if article_number:
        common_fields["szczegoly"] = article_number

    # Dispatch trójstronny: PATENT ma pierwszeństwo (rekord jawnie oznaczony
    # jako patent w wizardzie), w przeciwnym razie zachowanie sprzed tej
    # zmiany — binarny wybór po jest_wydawnictwem_zwartym (back-compat: nowe
    # pole rodzaj_rekordu domyślnie CIAGLE, sesje które go nigdy nie ustawiły
    # dispatchują dokładnie jak dawniej).
    if session.rodzaj_rekordu == ImportSession.RodzajRekordu.PATENT:
        record = _create_patent(session, common_fields, normalized_data)
    else:
        # Patent has no fee fields (no ``ModelZOplataZaPublikacje``), so the
        # submission's fee declaration is applied to Wydawnictwo_* only.
        common_fields.update(_oplaty_ze_zgloszenia(session, user))
        if session.jest_wydawnictwem_zwartym:
            record = _create_wydawnictwo_zwarte(session, common_fields, normalized_data)
        else:
            record = _create_wydawnictwo_ciagle(session, common_fields, normalized_data)

    is_patent = session.rodzaj_rekordu == ImportSession.RodzajRekordu.PATENT

    _zapisz_slowa_kluczowe(session, record)
    _zapisz_licencje(session, record)

    # FD#620: autor bez dyscypliny na rok pracy, któremu operator wybrał
    # dyscyplinę z typowych — przypisz mu ją na ten rok (inaczej walidacja
    # rekordu autora odrzuci dyscyplinę).
    przypisz_brakujace_dyscypliny(session, record, user or session.created_by)
    _zapisz_pominietych_autorow(session, _add_authors_to_record(session, record))
    # Patent nie ma relacji ``streszczenia`` (tylko Wydawnictwo_Ciagle/Zwarte
    # ją mają) — @patent z polem abstract (typowy eksport Zotero) wywaliłby
    # tu AttributeError. Streszczenia patentu są poza zakresem modelu.
    if not is_patent:
        _create_streszczenia(session, record)
        _pokaz_uzyty_jezyk(session, user or session.created_by)

    if session.zrodlo and normalized_data.get("year"):
        from bpp.models.zrodlo import (
            uzupelnij_punktacje_z_zrodla,
        )

        # Pełny fill ze źródła (IF/kwartyle/SNIP + punkty_kbn); operator może
        # nadpisać punkty_kbn niżej.
        uzupelnij_punktacje_z_zrodla(record, session.zrodlo, normalized_data["year"])

    # Punktacja wybrana przez operatora w kroku „Punktacja" ma ostatnie słowo
    # (dla zwartych to jedyne źródło punkty_kbn; dla ciągłych — nadpisanie po
    # danych źródła, przy zachowaniu IF/kwartyli).
    punkty_operator = session.matched_data.get("punkty_kbn")
    if punkty_operator not in (None, ""):
        record.punkty_kbn = Decimal(str(punkty_operator))
        record.save(update_fields=["punkty_kbn"])

    # Patent nie idzie do PBN i NIE MA pola pbn_uid (tylko Wydawnictwo_* je
    # mają) — bez tego guardu stale pbn_mongo_id wywaliłby save(pbn_uid_id).
    if not is_patent:
        _link_pbn_uid(session, record)

    # Odpowiednik w repozytorium DSpace uczelni znaleziony po DOI w kroku
    # „Sprawdź w innych źródłach” — link „Repozytorium DSpace” od razu
    # na stronie pracy.
    _zapisz_odpowiednik_dspace(session, record)

    # Plik PDF, z którego odczytano dane, i pliki powiązanego zgłoszenia
    # — kopie jako niejawne elementy repozytorium rekordu.
    _dolacz_pliki_pracy(session, record, user)

    # FD#441: ślad na stronie „Historia" rekordu w adminie (kto, skąd).
    zapisz_utworzenie(user or session.created_by, record, komunikat_utworzenia(session))

    return record
