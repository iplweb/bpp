"""Helper utilities used across deduplikator_autorow views.

Contains:
- ``group_required`` decorator (auth + group membership check)
- session navigation helpers (``_get_excluded_authors_from_session``,
  ``_handle_*``)
- duplicate-data builders (``_build_*``, ``_add_dyscypliny_to_duplicates``)
- param resolution helpers (``_read_param``, ``_resolve_autor_id``,
  ``_scientist_id_to_autor_id``)
- scan/candidate query helpers (``get_running_scan``,
  ``_get_pending_candidates_for_main_autor``, ``_get_next_candidate_group``)

Public symbols re-exported via ``deduplikator_autorow.views`` for backward
compatibility.
"""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from bpp.models import Autor
from bpp.models.cache import Rekord
from ewaluacja_common.okres import okres_dla_request
from pbn_api.models import Scientist

from ..models import DuplicateCandidate, DuplicateScanRun
from ..utils import (
    count_authors_with_lastname,
    search_author_by_lastname,
    znajdz_pierwszego_autora_z_duplikatami,
)
from ..utils.constants import DOMYSLNE_LATA_PRIORYTETU
from ..utils.reason_display import enrich_reasons

# Minimalny próg pewności do wyświetlania duplikatów
# Duplikaty z pewnością poniżej tego progu nie będą pokazywane
MIN_PEWNOSC_DO_WYSWIETLENIA = 50


def group_required(group_name):
    """
    Decorator that requires user to be logged in and belong to a specific group.
    """

    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapper(request, *args, **kwargs):
            if (
                not request.user.is_superuser
                and not request.user.groups.filter(name=group_name).exists()
            ):
                raise PermissionDenied
            return view_func(request, *args, **kwargs)

        return wrapper

    return decorator


def _get_excluded_authors_from_session(request):
    """Get excluded authors from session as Scientist objects."""
    skipped_authors_ids = request.session.get("skipped_authors", [])
    if skipped_authors_ids:
        return list(Scientist.objects.filter(pk__in=skipped_authors_ids))
    return []


def _handle_search_request(search_lastname, lata=DOMYSLNE_LATA_PRIORYTETU):
    """Handle search request and return scientist and count."""
    scientist = search_author_by_lastname(
        search_lastname, excluded_authors=None, lata=lata
    )
    search_results_count = count_authors_with_lastname(search_lastname)
    return scientist, search_results_count


def _clear_navigation_session(request):
    """Clear skipped authors and navigation history from session."""
    if "skipped_authors" in request.session:
        del request.session["skipped_authors"]
    if "navigation_history" in request.session:
        del request.session["navigation_history"]
    request.session.modified = True


def _handle_go_previous(request, navigation_history, excluded_authors):
    """Handle 'go previous' navigation action."""
    lata = lata_okresu(request)
    if not navigation_history:
        return znajdz_pierwszego_autora_z_duplikatami(excluded_authors, lata)

    previous_scientist_id = navigation_history.pop()
    request.session["navigation_history"] = navigation_history
    request.session.modified = True

    try:
        return Scientist.objects.get(pk=previous_scientist_id)
    except Scientist.DoesNotExist:
        return znajdz_pierwszego_autora_z_duplikatami(excluded_authors, lata)


def _handle_skip_current(request, scientist, excluded_authors):
    """Handle 'skip current' navigation action."""
    if not scientist:
        return scientist

    # Save to navigation history
    if "navigation_history" not in request.session:
        request.session["navigation_history"] = []
    request.session["navigation_history"].append(scientist.pk)

    # Add to skipped
    if "skipped_authors" not in request.session:
        request.session["skipped_authors"] = []
    if scientist.pk not in request.session["skipped_authors"]:
        request.session["skipped_authors"].append(scientist.pk)
    request.session.modified = True

    # Find next author
    excluded_authors.append(scientist)
    return znajdz_pierwszego_autora_z_duplikatami(
        excluded_authors, lata_okresu(request)
    )


def _calculate_year_range(queryset):
    """Calculate year range from a queryset with 'rok' field."""
    lata = queryset.filter(rok__isnull=False).values_list("rok", flat=True)
    if not lata:
        return None

    min_rok = min(lata)
    max_rok = max(lata)
    if min_rok == max_rok:
        return str(min_rok)
    return f"{min_rok}-{max_rok}"


def _build_duplicate_publication_data(autor, metryka):
    """Build publication data for a duplicate author."""
    publikacje = Rekord.objects.prace_autora(autor)[:500]
    publikacje_count = Rekord.objects.prace_autora(autor).count()
    year_range = _calculate_year_range(Rekord.objects.prace_autora(autor))

    return {
        "autor": autor,
        "publikacje": publikacje,
        "publikacje_count": publikacje_count,
        "publikacje_year_range": year_range,
    }


def okres_pk_dla_skanu(request):
    """pk okresu ewaluacji wybranego na pasku okresu — przekazywany do zadania
    skanu (zadanie Celery nie czyta sesji). ``None``, gdy brak okresów."""
    okres = okres_dla_request(request)
    return okres.pk if okres is not None else None


def lata_okresu(request):
    """``(rok_od, rok_do)`` okresu ewaluacji wybranego na pasku okresu."""
    okres = okres_dla_request(request)
    if okres is None:
        return DOMYSLNE_LATA_PRIORYTETU
    return okres.rok_od, okres.rok_do


def _add_dyscypliny_to_duplicates(duplikaty_z_publikacjami, rok_od, rok_do):
    """Dyscypliny duplikatów z lat ``rok_od``–``rok_do`` (wybrany okres)."""
    from bpp.models import Autor_Dyscyplina

    for duplikat_data in duplikaty_z_publikacjami:
        duplikat_data["dyscypliny"] = (
            Autor_Dyscyplina.objects.filter(
                autor=duplikat_data["autor"], rok__gte=rok_od, rok__lte=rok_do
            )
            .select_related("dyscyplina_naukowa", "subdyscyplina_naukowa")
            .order_by("rok")
        )


def _build_context_from_candidate(candidate, glowny_autor):
    """Build publication data for a duplicate from stored DuplicateCandidate."""
    publikacje = Rekord.objects.prace_autora(candidate.duplicate_autor)[:500]
    publikacje_count = candidate.duplicate_publications_count
    year_range = _calculate_year_range(
        Rekord.objects.prace_autora(candidate.duplicate_autor)
    )

    # Display percent: znormalizowane 0..1 → 0..100, zaokrąglone i sklampowane.
    # Surowy confidence_score może być < 0 lub > 100 i historycznie pokazywał
    # użytkownikom wartości w rodzaju 140% — confidence_percent jest jedynym
    # polem, które gwarantuje sensowny zakres do prezentacji.
    pewnosc_display = max(0, min(100, round((candidate.confidence_percent or 0) * 100)))

    return {
        "autor": candidate.duplicate_autor,
        "publikacje": publikacje,
        "publikacje_count": publikacje_count,
        "publikacje_year_range": year_range,
        "analiza": {
            "autor": candidate.duplicate_autor,
            "pewnosc": pewnosc_display,
            "powody_podobienstwa": enrich_reasons(candidate.reasons),
        },
        "candidate_id": candidate.pk,  # For marking as not duplicate
    }


def _read_param(request, *names):
    """Pierwszy niepusty parametr z treści POST (próbuje kolejnych nazw).

    Tylko POST: parametry operacji zmieniających dane nie mogą przychodzić
    z adresu (query string), bo taki adres da się podsunąć jako zwykły link.
    """
    for name in names:
        val = request.POST.get(name)
        if val:
            return val
    return None


def _scientist_id_to_autor_id(scientist_id):
    """Map Scientist PK to Autor PK via rekord_w_bpp. Returns None if not found."""
    try:
        sci = Scientist.objects.get(pk=scientist_id)
    except Scientist.DoesNotExist:
        return None
    autor = sci.rekord_w_bpp
    return autor.pk if autor is not None else None


def _resolve_autor_id(request, autor_param, scientist_param):
    """Resolve Autor PK from preferred autor_param or legacy scientist_param.

    Preference: explicit autor_id over scientist_id (mapped via rekord_w_bpp).
    """
    autor_id = _read_param(request, autor_param)
    if autor_id:
        return autor_id
    sci_id = _read_param(request, scientist_param)
    if sci_id:
        return _scientist_id_to_autor_id(sci_id)
    return None


def get_running_scan():
    """Get the currently running scan, if any."""
    return DuplicateScanRun.objects.filter(
        status=DuplicateScanRun.Status.RUNNING
    ).first()


def _get_pending_candidates_for_main_autor(main_autor_id, scan_run):
    """Get pending duplicate candidates for a specific main author."""
    return (
        DuplicateCandidate.objects.filter(
            scan_run=scan_run,
            main_autor_id=main_autor_id,
            status=DuplicateCandidate.Status.PENDING,
        )
        .select_related("main_autor", "duplicate_autor")
        .order_by("-priority", "-confidence_score")
    )


def _get_next_candidate_group(
    scan_run,
    skip_count=0,
    mode="both",
    confidence_band="all",
    confidence_threshold_frac=0.5,
):
    """
    Get the next group of candidates (all for the same main author).
    Returns (main_autor, candidates_queryset, skip_count) or (None, None, 0)
    if no more pending.

    Args:
        scan_run: The scan run to get candidates from
        skip_count: Number of main authors to skip (offset)
        mode: Filter by scan_mode ("pbn", "general", or "both"). When "both",
            PBN candidates are sorted before general (PBN is canonical).
        confidence_band: "all" / "high" / "low". high = confidence_percent
            >= threshold; low = strictly below threshold.
        confidence_threshold_frac: próg jako ułamek 0..1 (np. 0.5 dla 50%).

    Returns:
        Tuple of (main_autor, candidates_queryset, current_skip_count)
    """
    from django.db.models import Case, IntegerField, Value, When

    qs = DuplicateCandidate.objects.filter(
        scan_run=scan_run,
        status=DuplicateCandidate.Status.PENDING,
    )
    if mode != "both":
        qs = qs.filter(scan_mode=mode)
    if confidence_band == "high":
        qs = qs.filter(confidence_percent__gte=confidence_threshold_frac)
    elif confidence_band == "low":
        qs = qs.filter(confidence_percent__lt=confidence_threshold_frac)

    # Annotate then iterate to dedupe in stable order. PostgreSQL's
    # DISTINCT + ORDER BY semantics require ordering columns in SELECT,
    # which Django's .values_list().distinct() may strip when an
    # annotation is involved — leading to runtime errors or
    # non-deterministic ordering. Materialize to Python and dedupe
    # explicitly: simple, deterministic, side-effect free.
    rows = (
        qs.annotate(
            mode_order=Case(
                When(scan_mode="pbn", then=Value(0)),
                When(scan_mode="general", then=Value(1)),
                default=Value(2),
                output_field=IntegerField(),
            )
        )
        .order_by("mode_order", "-priority", "-confidence_score", "main_autor_id")
        .values_list("main_autor_id", flat=True)
    )

    # Stable dedupe preserving order of first occurrence.
    seen: set[int] = set()
    main_autor_ids: list[int] = []
    for pk in rows:
        if pk not in seen:
            seen.add(pk)
            main_autor_ids.append(pk)

    if not main_autor_ids:
        return None, None, 0

    # Ensure skip_count is within bounds
    if skip_count >= len(main_autor_ids):
        skip_count = 0  # Wrap around to beginning

    # Get the main author at the skip_count position
    main_autor_id = main_autor_ids[skip_count]

    try:
        main_autor = Autor.objects.get(pk=main_autor_id)
    except Autor.DoesNotExist:
        return None, None, 0

    # Get all pending candidates for this main author
    candidates = _get_pending_candidates_for_main_autor(main_autor_id, scan_run)

    return main_autor, candidates, skip_count
