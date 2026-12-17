"""Renderery kroków wizarda HTMX (verify / source / authors / review).

Każdy krok ma parę funkcji:

* ``_<step>_context`` — zbuduj słownik kontekstu szablonu,
* ``_render_<step>_step`` — odpowiedź dla request-a HTMX (partial + push URL),
* ``_render_<step>_full`` — pełna strona (np. wejście GET-em na link).

Plus pomocnicze: ``_find_duplicates``, ``_is_chapter``, ``_is_crossref_data``.
"""

import json

from django.shortcuts import render
from django.urls import reverse

from bpp import const
from bpp.const import CHARAKTER_OGOLNY_ROZDZIAL
from bpp.models import Wydawnictwo_Ciagle, Wydawnictwo_Zwarte
from bpp.punktacja_sugestia import (
    RodzajBraku,
    SugestiaPunktacji,
    tryb_hst_dyscyplin,
    zaproponuj_punkty_ciagle,
    zaproponuj_punkty_zwarte,
)
from crossref_bpp.core import Komparator
from crossref_bpp.duplikaty import ostrzez_o_zduplikowanych_zrodlach
from import_common.normalization import normalize_doi
from pbn_api.models import Publication as PBNPublication

from .. import openaccess_pbn
from ..crossref_fields import categorize_crossref_fields
from ..dspace_fields import categorize_dspace_fields
from ..forms import PunktacjaForm, SourceForm, VerifyForm
from ..inny_pbn_uid import imiennicy, wiersze_bez_zgody
from ..models import ImportedAuthor, ImportSession
from ..providers.crossref import jest_licencja_cc
from .authors import (
    _niedopasowani_bez_odpowiednika_pbn,
    _orcid_settable_qs,
    skad_orcid,
)
from .helpers import (
    STEP_AUTHORS,
    STEP_KLASYFIKACJA,
    STEP_PUNKTACJA,
    STEP_REVIEW,
    STEP_SOURCE,
    STEP_VERIFY,
    STEP_ZRODLA,
    _get_crossref_mapper,
    _push_url,
    _render_full_page,
    _with_breadcrumbs_oob,
)


def _wylacz_pola_w_podgladzie(form, session):
    """Podgląd sesji zakończonej: wszystkie pola formularza wyłączone —
    także widżety select2, których nie wyłącza ``<fieldset disabled>``."""
    if session.tylko_do_odczytu:
        for pole in form.fields.values():
            pole.disabled = True
    return form


def _find_duplicates(session):
    """Szukaj duplikatów po DOI i tytule w tabelach publikacji.

    Zwraca listę krotek (publikacja, metoda_dopasowania) lub [].
    Szuka bezpośrednio w tabelach Wydawnictwo_Ciagle
    i Wydawnictwo_Zwarte (nie w zmaterializowanym widoku).
    """
    results = []
    seen_pks = set()

    doi = session.normalized_data.get("doi")
    if doi:
        normalized = normalize_doi(doi)
        if normalized:
            for model in (Wydawnictwo_Ciagle, Wydawnictwo_Zwarte):
                for pub in model.objects.filter(doi__iexact=normalized)[:5]:
                    key = (type(pub).__name__, pub.pk)
                    if key not in seen_pks:
                        seen_pks.add(key)
                        results.append((pub, "DOI"))

    title = session.normalized_data.get("title", "")
    if title and len(title) >= 10:
        # Patent nie ma DOI — dopasowanie tylko po tytule (tytul_oryginalny).
        from bpp.models import Patent

        for model in (Wydawnictwo_Ciagle, Wydawnictwo_Zwarte, Patent):
            for pub in model.objects.filter(tytul_oryginalny__iexact=title)[:5]:
                key = (type(pub).__name__, pub.pk)
                if key not in seen_pks:
                    seen_pks.add(key)
                    results.append((pub, "tytuł"))

    return results


def _is_crossref_data(raw_data):
    """Heurystyka: czy raw_data to JSON z CrossRef API."""
    if not raw_data or not isinstance(raw_data, dict):
        return False
    return bool({"DOI", "type"} & raw_data.keys())


def _is_chapter(session):
    """Czy sesja dotyczy rozdziału (charakter_ogolny == 'roz')."""
    return (
        session.charakter_formalny_id
        and session.charakter_formalny.charakter_ogolny == CHARAKTER_OGOLNY_ROZDZIAL
    )


# --- Verify step --------------------------------------------------------------


def _patent_verify_initial(session):
    """Round-trip-safe initial dla pól patentowych w kroku Verify.

    Czyta najpierw jawne klucze zapisane przez poprzedni submit; best-effort
    z BibTeX (dopasowanie ``rodzaj_prawa`` po nazwie ``patent_type``) stosuje
    się TYLKO gdy klucz nieobecny (pierwsze wejście). Rozróżnienie „klucz
    obecny = None" (operator wyczyścił pole) vs „klucz nieobecny" (pierwszy
    raz) chroni przed nadpisaniem wyborów operatora przy powrocie do kroku.
    """
    from .publikacja import _resolve_rodzaj_prawa

    nd = session.normalized_data
    initial = {
        "numer_zgloszenia": nd.get("patent_number"),
        "data_zgloszenia": nd.get("filing_date"),
        "numer_prawa_wylacznego": nd.get("patent_grant_number"),
        "data_decyzji": nd.get("grant_date"),
        "uprawniony": nd.get("patent_holder"),
    }
    if "rodzaj_prawa_id" in nd:
        # Jawny wybór operatora (nawet None = świadomie wyczyszczone).
        initial["rodzaj_prawa"] = nd.get("rodzaj_prawa_id")
    else:
        rp = _resolve_rodzaj_prawa(nd.get("patent_type"))
        initial["rodzaj_prawa"] = rp.pk if rp else None
    if "wdrozenie" in nd:
        initial["wdrozenie"] = nd.get("wdrozenie")
    if "wydzial_id" in nd:
        initial["wydzial"] = nd.get("wydzial_id")
    return initial


def _verify_context(request, session, form=None):
    """Przygotuj kontekst dla kroku weryfikacji."""
    pub_type = session.normalized_data.get("publication_type")
    mapper = _get_crossref_mapper(pub_type)
    is_patent = session.rodzaj_rekordu == ImportSession.RodzajRekordu.PATENT

    if form is None:
        initial = {"rok": session.normalized_data.get("year")}
        if is_patent:
            initial["rodzaj_rekordu"] = ImportSession.RodzajRekordu.PATENT
            initial.update(_patent_verify_initial(session))
        else:
            initial["typ_kbn"] = session.typ_kbn_id
            if initial["typ_kbn"] is None and mapper:
                # Sesje sprzed FD#639 (albo mapowanie uzupełnione później):
                # podpowiedź typu MNiSW wprost z mapowania typów CrossRef.
                initial["typ_kbn"] = mapper.typ_kbn_bpp_id
            initial["jezyk"] = session.jezyk_id
            # Użyj wartości sesji gdy istnieją (user już submitował), inaczej
            # auto-podpowiedź z mappera CrossRef. rodzaj_rekordu (radio)
            # zastępuje dawny boolean jest_wydawnictwem_zwartym.
            zwarte = None
            if session.charakter_formalny_id:
                initial["charakter_formalny"] = session.charakter_formalny_id
                zwarte = session.jest_wydawnictwem_zwartym
            elif mapper:
                # Rodzaj rekordu podpowiadamy z typu publikacji także wtedy,
                # gdy typ nie ma zamapowanego charakteru formalnego (FD#624:
                # ``@book`` domyślnie zaznaczał „Wydawnictwo ciągłe").
                zwarte = mapper.jest_wydawnictwem_zwartym
                if mapper.charakter_formalny_bpp_id:
                    initial["charakter_formalny"] = mapper.charakter_formalny_bpp_id
            initial["rodzaj_rekordu"] = (
                ImportSession.RodzajRekordu.ZWARTE
                if zwarte
                else ImportSession.RodzajRekordu.CIAGLE
            )
        form = VerifyForm(initial=initial, ukryty_jezyk=session.ukryty_jezyk)
    _wylacz_pola_w_podgladzie(form, session)

    # Podgląd sesji zakończonej: utworzony rekord nie jest „duplikatem”.
    existing = [] if session.tylko_do_odczytu else _find_duplicates(session)

    doi = session.normalized_data.get("doi")
    # FD#512: brakujące pola importer dociąga z CrossRef sam. Przycisk
    # zastępujący sesję danymi z CrossRef zostaje na wypadek, gdy dane
    # źródła głównego są błędne (tytuł, lista autorów) — łączenie źródeł
    # ich nie nadpisuje. Znika, gdy CrossRef nie zna tego DOI.
    crossref_nie_zna = any(
        z.get("zrodlo") == "CrossRef" and z.get("stan") == "brak"
        for z in session.normalized_data.get("zrodla_dodatkowe") or []
    )
    suggest_crossref = bool(
        doi
        and session.provider_name != "CrossRef"
        and not crossref_nie_zna
        # Podgląd sesji zakończonej: bez propozycji ponownego pobrania.
        and not session.tylko_do_odczytu
    )

    # Diagnostyka pól z API
    raw_data = session.raw_data
    field_categories = None
    raw_json_pretty = None
    if raw_data and isinstance(raw_data, dict):
        if session.provider_name == "DSpace":
            field_categories = categorize_dspace_fields(raw_data)
        elif _is_crossref_data(raw_data):
            field_categories = categorize_crossref_fields(raw_data)
        raw_json_pretty = json.dumps(
            raw_data,
            indent=2,
            ensure_ascii=False,
            sort_keys=True,
        )

    # Źródło wskazało język, który jest ukryty: uprzedzamy, co zrobi z nim
    # utworzenie rekordu (zależy od ustawienia uczelni; FD#513).
    ukryty_jezyk = None if is_patent else session.ukryty_jezyk
    komunikat_o_jezyku = (
        ukryty_jezyk.komunikat_ukryty(session.uczelnia) if ukryty_jezyk else ""
    )

    return {
        "session": session,
        "form": form,
        "is_patent": is_patent,
        "komunikat_o_jezyku": komunikat_o_jezyku,
        "existing": existing,
        "auto_charakter": (
            mapper.charakter_formalny_bpp
            if mapper and mapper.charakter_formalny_bpp_id
            else None
        ),
        "auto_zwarte": (mapper.jest_wydawnictwem_zwartym if mapper else None),
        "auto_typ_kbn": (
            mapper.typ_kbn_bpp if mapper and mapper.typ_kbn_bpp_id else None
        ),
        # Typ rozpoznany, ale bez zamapowanego charakteru formalnego: rodzaj
        # rekordu i tak jest podpowiedziany, charakter wybiera operator.
        "auto_tylko_rodzaj": bool(
            mapper and not mapper.charakter_formalny_bpp_id and not is_patent
        ),
        "suggest_crossref": suggest_crossref,
        "crossref_doi": doi if suggest_crossref else None,
        "field_categories": field_categories,
        # FD#638: do którego pola „Dostęp dnia” trafi data z CrossRef.
        "dostep_dnia_wolny": jest_licencja_cc(
            session.normalized_data.get("license_url")
        ),
        "raw_json_pretty": raw_json_pretty,
    }


def _render_verify_step(request, session, form=None):
    """Renderuj partial weryfikacji z HX-Push-Url."""
    ctx = _verify_context(request, session, form)
    url = reverse(
        "importer_publikacji:verify",
        kwargs={"session_id": session.pk},
    )
    response = render(request, STEP_VERIFY, ctx)
    response = _with_breadcrumbs_oob(response, request, session)
    return _push_url(response, url)


def _render_verify_full(request, session, form=None):
    """Renderuj pełną stronę z krokiem weryfikacji."""
    ctx = _verify_context(request, session, form)
    return _render_full_page(request, STEP_VERIFY, ctx)


def _render_klasyfikacja_step(request, session, form=None):
    """Partial kroku „Klasyfikacja” (formularz rodzaju rekordu, roku, typu…)
    z HX-Push-Url. Dane pracy ogląda się krok wcześniej (``verify``)."""
    ctx = _verify_context(request, session, form)
    url = reverse(
        "importer_publikacji:klasyfikacja",
        kwargs={"session_id": session.pk},
    )
    response = render(request, STEP_KLASYFIKACJA, ctx)
    response = _with_breadcrumbs_oob(response, request, session)
    return _push_url(response, url)


def _render_klasyfikacja_full(request, session, form=None):
    """Pełna strona z krokiem „Klasyfikacja”."""
    ctx = _verify_context(request, session, form)
    return _render_full_page(request, STEP_KLASYFIKACJA, ctx)


# --- Source step --------------------------------------------------------------


def _source_initial_from_session(session):
    """Odczytaj initial z zapisanych wartości sesji."""
    initial = {}
    if session.zrodlo_id:
        initial["zrodlo"] = session.zrodlo_id
    if session.wydawca_id:
        initial["wydawca"] = session.wydawca_id
    wydawca_opis = session.matched_data.get("wydawca_opis", "")
    if wydawca_opis:
        initial["wydawca_opis"] = wydawca_opis
    if session.wydawnictwo_nadrzedne_id:
        initial["wydawnictwo_nadrzedne"] = session.wydawnictwo_nadrzedne_id
    if session.wydawnictwo_nadrzedne_w_pbn_id:
        initial["wydawnictwo_nadrzedne_w_pbn"] = session.wydawnictwo_nadrzedne_w_pbn_id
    return initial


def _porownaj_zrodlo_sesji(session):
    """Dopasuj źródło sesji: ISSN/e-ISSN ma pierwszeństwo przed tytułem (FD#451).

    Zwraca ``None``, gdy dane nie mają ani tytułu źródła, ani ISSN-u.
    """
    nd = session.normalized_data or {}
    source_title = nd.get("source_title")
    issn = nd.get("issn")
    e_issn = nd.get("e_issn")
    if not (source_title or issn or e_issn):
        return None
    return Komparator.porownaj_zrodlo(source_title, issn=issn, e_issn=e_issn)


def _source_initial_auto_match(session):
    """Auto-matching źródła i wydawcy z normalized_data."""
    initial = {}
    nd = session.normalized_data
    src = _porownaj_zrodlo_sesji(session)
    if src is not None and src.rekord_po_stronie_bpp:
        initial["zrodlo"] = src.rekord_po_stronie_bpp.pk

    publisher = nd.get("publisher")
    if publisher:
        pub = Komparator.porownaj_publisher(publisher)
        if pub.rekord_po_stronie_bpp:
            initial["wydawca"] = pub.rekord_po_stronie_bpp.pk
        else:
            initial["wydawca_opis"] = publisher
    return initial


def _wydawnictwo_nadrzedne_po_doi(session):
    """Wydawnictwo nadrzędne rozdziału po DOI z CrossRef (FD#638).

    CrossRef podaje DOI książki w ``relation.is-part-of``. Szukamy jej
    najpierw w BPP, potem wśród publikacji PBN. Zwraca parę
    ``(wydawnictwo_zwarte, publikacja_pbn)`` — co najwyżej jedno niepuste.
    """
    doi = (session.normalized_data or {}).get("doi_nadrzednego")
    if not doi or not _is_chapter(session):
        return None, None
    wydawnictwo = (
        Wydawnictwo_Zwarte.objects.filter(doi__iexact=doi)
        .order_by("-ostatnio_zmieniony")
        .first()
    )
    if wydawnictwo is not None:
        return wydawnictwo, None
    return None, PBNPublication.objects.filter(doi__iexact=doi).first()


def _ostrzez_o_duplikatach_zrodla(request, session):
    """Po auto-matchu źródła odeślij do deduplikatora, jeśli dopasowanie
    zablokowały zduplikowane źródła (ta sama nazwa, różne ISSN)."""
    ostrzez_o_zduplikowanych_zrodlach(request, _porownaj_zrodlo_sesji(session))


def _source_context(request, session, form=None):
    """Przygotuj kontekst dla kroku źródła."""
    is_chapter = _is_chapter(session)
    nadrzedne = session.wydawnictwo_nadrzedne
    nadrzedne_w_pbn = session.wydawnictwo_nadrzedne_w_pbn

    if form is None:
        initial = _source_initial_from_session(session)
        if not initial:
            initial = _source_initial_auto_match(session)
            _ostrzez_o_duplikatach_zrodla(request, session)
            nadrzedne, nadrzedne_w_pbn = _wydawnictwo_nadrzedne_po_doi(session)
            if nadrzedne is not None:
                initial["wydawnictwo_nadrzedne"] = nadrzedne.pk
            if nadrzedne_w_pbn is not None:
                initial["wydawnictwo_nadrzedne_w_pbn"] = nadrzedne_w_pbn.pk
        form = SourceForm(initial=initial)
    _wylacz_pola_w_podgladzie(form, session)

    return {
        "session": session,
        "form": form,
        "is_chapter": is_chapter,
        "wydawnictwo_nadrzedne_obj": nadrzedne,
        "wydawnictwo_nadrzedne_w_pbn_obj": nadrzedne_w_pbn,
        # FD#638: DOI książki z CrossRef — podpowiedź dla redaktora.
        "doi_nadrzednego": (
            (session.normalized_data or {}).get("doi_nadrzednego")
            if is_chapter
            else None
        ),
    }


def _render_source_step(request, session, form=None):
    """Renderuj partial źródła z HX-Push-Url."""
    ctx = _source_context(request, session, form)
    url = reverse(
        "importer_publikacji:source",
        kwargs={"session_id": session.pk},
    )
    response = render(request, STEP_SOURCE, ctx)
    response = _with_breadcrumbs_oob(response, request, session)
    return _push_url(response, url)


def _render_source_full(request, session, form=None):
    """Renderuj pełną stronę z krokiem źródła."""
    ctx = _source_context(request, session, form)
    return _render_full_page(request, STEP_SOURCE, ctx)


# --- Authors step -------------------------------------------------------------


def _authors_context(request, session):
    """Przygotuj kontekst dla kroku autorów."""
    from django.db.models import Prefetch

    from ..models import ImportedAuthor_Candidate
    from .authors import niezgodne_identyfikatory
    from .publikacja import pk_zdublowanych_autorow

    candidates_qs = ImportedAuthor_Candidate.objects.select_related(
        "autor", "autor__aktualna_jednostka"
    ).order_by("-pewnosc", "-publikacji_count")
    all_authors = (
        session.authors.select_related(
            "matched_autor",
            "matched_jednostka",
            "matched_dyscyplina",
        )
        .prefetch_related(Prefetch("candidates", queryset=candidates_qs))
        .all()
    )
    total = all_authors.count()

    stats = {
        "total": total,
        "matched": all_authors.exclude(
            match_status=(ImportedAuthor.MatchStatus.UNMATCHED)
        ).count(),
        "auto_exact": all_authors.filter(
            match_status=(ImportedAuthor.MatchStatus.AUTO_EXACT)
        ).count(),
        "auto_loose": all_authors.filter(
            match_status=(ImportedAuthor.MatchStatus.AUTO_LOOSE)
        ).count(),
        "manual": all_authors.filter(
            match_status=(ImportedAuthor.MatchStatus.MANUAL)
        ).count(),
        "unmatched": all_authors.filter(
            match_status=(ImportedAuthor.MatchStatus.UNMATCHED)
        ).count(),
    }

    # FD#512: autor z innym PBN UID to nie dopasowanie.
    stats["inny_pbn_uid"] = len(wiersze_bez_zgody(session))
    stats["imiennicy"] = sum(1 for a in all_authors if imiennicy(a))
    stats["do_utworzenia"] = stats["unmatched"] - stats["imiennicy"]

    do_ustawienia = list(_orcid_settable_qs(session).select_related("session"))
    orcid_settable_count = len(do_ustawienia)
    # Napis przycisku mówi, skąd ORCID-y: „danych z Crossrefu” itd.
    orcid_zrodla = " i ".join(
        dict.fromkeys(
            skad_orcid(w).removeprefix("w ").removeprefix("danych ")
            for w in do_ustawienia
        )
    )

    return {
        "session": session,
        "authors": all_authors,
        # BPP-3V: wiersze z tą samą osobą i typem — czerwona ramka w tabeli.
        "zdublowani_pk": pk_zdublowanych_autorow(session),
        # BPP-3V: ORCID / PBN UID ze źródła wskazujący kogoś innego.
        "niezgodne_identyfikatory": niezgodne_identyfikatory(session),
        "stats": stats,
        "orcid_settable_count": orcid_settable_count,
        "orcid_zrodla": orcid_zrodla,
        # FD#510: ilu z niedopasowanych powstałoby bez odpowiednika w PBN
        # (None = zbyt wielu, by sprawdzać przy każdym wyświetleniu).
        "bez_odpowiednika_pbn": _niedopasowani_bez_odpowiednika_pbn(session),
        # „Wstecz" z Autorów: patent pomija Source → cofa do Verify.
        "is_patent": session.rodzaj_rekordu == ImportSession.RodzajRekordu.PATENT,
    }


def _render_authors_step(request, session, error=None):
    """Renderuj partial autorów z HX-Push-Url."""
    ctx = _authors_context(request, session)
    if error:
        ctx["error"] = error
    url = reverse(
        "importer_publikacji:authors",
        kwargs={"session_id": session.pk},
    )
    response = render(request, STEP_AUTHORS, ctx)
    response = _with_breadcrumbs_oob(response, request, session)
    return _push_url(response, url)


def _render_authors_full(request, session):
    """Renderuj pełną stronę z krokiem autorów."""
    ctx = _authors_context(request, session)
    return _render_full_page(request, STEP_AUTHORS, ctx)


# --- Review step --------------------------------------------------------------


def _tytul_z_pbn(pub):
    """Tytuł pracy z bieżącej wersji w PBN."""
    wersja = pub.current_version or {}
    return (wersja.get("object") or {}).get("title") or pub.title or "(bez tytułu)"


def _review_context(request, session):
    """Przygotuj kontekst dla kroku przeglądu."""
    from .publikacja import licencja_z_adresu

    authors = session.authors.select_related(
        "matched_autor",
        "matched_jednostka",
        "matched_dyscyplina",
    ).exclude(matched_autor=None)

    is_patent = session.rodzaj_rekordu == ImportSession.RodzajRekordu.PATENT

    # Krok wstecz z przeglądu: patent pomija PBN → cofa do punktacji; dla
    # źródeł NIE-PBN prowadzi do kroku „Sprawdź w PBN", dla źródła PBN —
    # bezpośrednio do punktacji (krok PBN pominięty).
    back_step = "punktacja"
    back_step_url = reverse(
        f"importer_publikacji:{back_step}",
        kwargs={"session_id": session.pk},
    )

    from .pbn_search import _pbn_url, _selected_pbn_publication

    odpowiednik = None if is_patent else _selected_pbn_publication(session)

    ctx = {
        "session": session,
        "authors": authors,
        "odpowiednik_pbn": odpowiednik,
        "odpowiednik_pbn_tytul": _tytul_z_pbn(odpowiednik) if odpowiednik else "",
        "odpowiednik_pbn_url": (
            _pbn_url(session.uczelnia, odpowiednik.pk) if odpowiednik else None
        ),
        "data": session.normalized_data,
        "licencja_bpp": licencja_z_adresu(session.normalized_data.get("license_url")),
        # FD#722: pozostałe dane Open Access z PBN.
        "openaccess_pbn": (
            []
            if is_patent
            else openaccess_pbn.opis_dla_redaktora(
                Wydawnictwo_Zwarte
                if session.jest_wydawnictwem_zwartym
                else Wydawnictwo_Ciagle,
                session.normalized_data.get(openaccess_pbn.KLUCZ),
            )
        ),
        "back_step_url": back_step_url,
        "is_patent": is_patent,
    }

    if is_patent:
        # Rozwiąż FK (id → obiekt) do wyświetlenia nazw na przeglądzie.
        from bpp.models import Jednostka, Rodzaj_Prawa_Patentowego

        nd = session.normalized_data
        rp_id = nd.get("rodzaj_prawa_id")
        ctx["patent_rodzaj_prawa"] = (
            Rodzaj_Prawa_Patentowego.objects.filter(pk=rp_id).first() if rp_id else None
        )
        w_id = nd.get("wydzial_id")
        ctx["patent_wydzial"] = (
            Jednostka.objects.filter(pk=w_id).first() if w_id else None
        )

    if pokazac_utworz_i_pbn(request, session):
        ctx["show_save_and_pbn"] = True

    return ctx


def pokazac_utworz_i_pbn(request, session):
    """Czy pokazać przycisk „Utwórz i dodaj do kolejki eksportu PBN”."""
    from bpp.models import Uczelnia

    uczelnia = Uczelnia.objects.get_for_request(request)
    # Patent nie idzie do PBN — nigdy nie pokazuj „Zapisz i wyślij do PBN".
    return bool(
        session.rodzaj_rekordu != ImportSession.RodzajRekordu.PATENT
        and uczelnia is not None
        and uczelnia.pbn_integracja
        and uczelnia.pbn_aktualizuj_na_biezaco
    )


def _render_review_step(request, session, error=None, extra=None):
    """Renderuj partial przeglądu z HX-Push-Url."""
    ctx = _review_context(request, session)
    if error:
        ctx["error"] = error
    if extra:
        ctx.update(extra)
    url = reverse(
        "importer_publikacji:review",
        kwargs={"session_id": session.pk},
    )
    response = render(request, STEP_REVIEW, ctx)
    response = _with_breadcrumbs_oob(response, request, session)
    return _push_url(response, url)


def _render_review_full(request, session, error=None, extra=None):
    """Renderuj pełną stronę z krokiem przeglądu."""
    ctx = _review_context(request, session)
    if error:
        ctx["error"] = error
    if extra:
        ctx.update(extra)
    return _render_full_page(request, STEP_REVIEW, ctx)


def _tryb_hst_sesji(session):
    """Tryb HST z dyscyplin dopasowanych autorów (jak kalkulator slotów).

    ``True`` — wszystkie dyscypliny HST, ``False`` — żadna, ``None`` —
    mieszane albo brak dyscyplin.
    """
    return tryb_hst_dyscyplin(
        session.authors.exclude(matched_autor=None)
        .exclude(matched_dyscyplina=None)
        .values_list("matched_dyscyplina_id", flat=True)
    )


def _oblicz_sugestie(session):
    """Policz sugestię punktacji dla sesji (ciągłe/zwarte) + poziom wydawcy.

    Zwraca ``(SugestiaPunktacji, poziom_wydawcy|None)``. Nie dotyka rekordu —
    klasyfikacja z danych sesji (F2).
    """
    rok = session.normalized_data.get("year")

    # Patent nie ma źródła (zrodlo/wydawca) — brak podstawy do sugestii;
    # operator wpisuje punkty_kbn ręcznie.
    if session.rodzaj_rekordu == ImportSession.RodzajRekordu.PATENT:
        return (
            SugestiaPunktacji(
                None,
                rodzaj_braku=RodzajBraku.BRAK_DANYCH_ZRODLA,
                powod_braku="Patent nie ma źródła — brak sugestii punktacji.",
            ),
            None,
        )

    if not session.jest_wydawnictwem_zwartym:
        return zaproponuj_punkty_ciagle(session.zrodlo, rok), None

    wydawca = session.wydawca
    if wydawca is None:
        return (
            SugestiaPunktacji(
                None,
                rodzaj_braku=RodzajBraku.BRAK_WYDAWCY,
                powod_braku="Brak wydawcy — nie można zaproponować punktacji",
            ),
            None,
        )
    if not rok:
        return (
            SugestiaPunktacji(
                None,
                rodzaj_braku=RodzajBraku.BRAK_ROKU,
                powod_braku="Brak roku publikacji",
            ),
            None,
        )

    poziom = wydawca.get_tier(rok)
    cf = session.charakter_formalny
    matched = session.authors.exclude(matched_autor=None)
    sugestia = zaproponuj_punkty_zwarte(
        poziom=poziom,
        ksiazka=bool(cf and cf.charakter_sloty == const.CHARAKTER_SLOTY_KSIAZKA),
        rozdzial=bool(cf and cf.charakter_sloty == const.CHARAKTER_SLOTY_ROZDZIAL),
        autorstwo=matched.filter(typ_ogolny=const.TO_AUTOR).exists(),
        redakcja=matched.filter(typ_ogolny=const.TO_REDAKTOR).exists(),
        hst=_tryb_hst_sesji(session),
    )
    return sugestia, poziom


def _punktacja_context(request, session, form=None):
    from bpp.models import Punktacja_Zrodla

    sugestia, poziom = _oblicz_sugestie(session)
    rok = session.normalized_data.get("year")

    punktacja_zrodla = None
    if not session.jest_wydawnictwem_zwartym and session.zrodlo and rok:
        punktacja_zrodla = Punktacja_Zrodla.objects.filter(
            zrodlo=session.zrodlo, rok=rok
        ).first()

    # Zwiększenie HST dotyczy tylko wydawnictw zwartych. Gdy wszystkie
    # dyscypliny są HST, sugestia już je uwzględnia; gdy HST miesza się
    # z nie-HST — rekord dostaje punktację bazową i to mówi ostrzeżenie.
    hst = _tryb_hst_sesji(session) if session.jest_wydawnictwem_zwartym else False
    punktacja_hst = hst is True
    ostrzezenie_hst = (
        hst is None
        and session.jest_wydawnictwem_zwartym
        and any(
            a.matched_dyscyplina.dyscyplina_hst
            for a in session.authors.exclude(matched_autor=None)
            .exclude(matched_dyscyplina=None)
            .select_related("matched_dyscyplina")
        )
    )

    if form is None:
        zapisane = session.matched_data.get("punkty_kbn")
        initial = {
            "punkty_kbn": zapisane if zapisane not in (None, "") else sugestia.punkty
        }
        form = PunktacjaForm(initial=initial)
    _wylacz_pola_w_podgladzie(form, session)

    return {
        "session": session,
        "form": form,
        "sugestia": sugestia,
        "punktacja_zrodla": punktacja_zrodla,
        "poziom_wydawcy": poziom,
        "rok": rok,
        "ostrzezenie_hst": ostrzezenie_hst,
        "punktacja_hst": punktacja_hst,
    }


def _render_punktacja_step(request, session, form=None):
    ctx = _punktacja_context(request, session, form)
    url = reverse("importer_publikacji:punktacja", kwargs={"session_id": session.pk})
    response = render(request, STEP_PUNKTACJA, ctx)
    response = _with_breadcrumbs_oob(response, request, session)
    return _push_url(response, url)


def _render_punktacja_full(request, session, form=None):
    ctx = _punktacja_context(request, session, form)
    return _render_full_page(request, STEP_PUNKTACJA, ctx)


# --- PBN check step -----------------------------------------------------------


def _porownanie_z_pbn(session, z_pbn):
    """Wiersze tabeli „dane pracy ↔ PBN” w kroku 2."""
    dane = session.normalized_data or {}

    def autorzy(osoby):
        return len(osoby or [])

    wiersze = [
        ("Tytuł", dane.get("title"), z_pbn.title),
        ("Rok", dane.get("year"), z_pbn.year),
        ("DOI", dane.get("doi"), z_pbn.doi),
        ("Źródło", dane.get("source_title"), z_pbn.source_title),
        ("ISBN", dane.get("isbn"), z_pbn.isbn),
        ("Liczba autorów", autorzy(dane.get("authors")), autorzy(z_pbn.authors)),
    ]
    return [
        {"pole": pole, "nasze": nasze, "pbn": pbn}
        for pole, nasze, pbn in wiersze
        if nasze not in (None, "") or pbn not in (None, "")
    ]


def _zrodla_context(request, session, *, do_search=True, blad_wyboru=None):
    """Kontekst kroku 2 „Sprawdź w innych źródłach”.

    Import spoza PBN: gdy odpowiednik w PBN jest już wybrany, porównanie
    danych i wybór „Weź dane z PBN” / „Zostaw i uzupełnij”; gdy go nie ma —
    wyszukiwanie w PBN po DOI / tytule / ISBN / stronie WWW (wymaga
    zalogowania do PBN). Import z PBN: tylko wynik sprawdzenia w CrossRef.
    """
    from urllib.parse import quote

    from ..zrodla import _publikacja_odpowiednika
    from .pbn_search import (
        _operator_pbn_logged_in,
        _pbn_url,
        _search_pbn_equivalents,
        _selected_pbn_publication,
    )

    z_pbn_importu = session.provider_name == "PBN"
    selected = None if z_pbn_importu else _selected_pbn_publication(session)
    logged_in = _operator_pbn_logged_in(request.user, session.uczelnia)

    search = None
    # Podgląd sesji zakończonej (tylko do odczytu) nie szuka już w PBN.
    if session.tylko_do_odczytu:
        do_search = False
    if do_search and logged_in and selected is None and not z_pbn_importu:
        search = _search_pbn_equivalents(session, request.user)
        # needs_auth w trakcie wyszukiwania = token nieważny po stronie PBN
        if search.get("needs_auth"):
            logged_in = False

    porownanie = []
    if selected is not None:
        z_pbn = _publikacja_odpowiednika(selected.pk)
        if z_pbn is not None:
            porownanie = _porownanie_z_pbn(session, z_pbn)

    step_url = reverse("importer_publikacji:zrodla", kwargs={"session_id": session.pk})
    return {
        "session": session,
        "z_pbn_importu": z_pbn_importu,
        "logged_in": logged_in,
        "search": search,
        "selected": selected,
        "selected_pbn_url": _pbn_url(session.uczelnia, selected.pk)
        if selected
        else None,
        "porownanie": porownanie,
        "authorize_url": f"{reverse('pbn_api:authorize')}?next={quote(step_url)}",
        # Krok 2 w trakcie pierwszego przejścia — później wraca się tu
        # z przeglądu, żeby zmienić odpowiednik.
        "pierwsze_przejscie": session.status == ImportSession.Status.FETCHED,
        # Komunikat, gdy nie udało się wskazać rekordu (np. ręcznie wpisany
        # PBN UID, którego nie ma w PBN).
        "blad_wyboru": blad_wyboru,
    }


def _render_zrodla_step(request, session, *, do_search=True, blad_wyboru=None):
    """Renderuj partial kroku PBN z HX-Push-Url."""
    ctx = _zrodla_context(
        request, session, do_search=do_search, blad_wyboru=blad_wyboru
    )
    url = reverse("importer_publikacji:zrodla", kwargs={"session_id": session.pk})
    response = render(request, STEP_ZRODLA, ctx)
    response = _with_breadcrumbs_oob(response, request, session)
    return _push_url(response, url)


def _render_zrodla_full(request, session, *, do_search=True):
    """Renderuj pełną stronę z krokiem PBN."""
    ctx = _zrodla_context(request, session, do_search=do_search)
    return _render_full_page(request, STEP_ZRODLA, ctx)
