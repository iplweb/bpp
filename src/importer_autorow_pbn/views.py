import logging
from datetime import datetime

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.db import models, transaction
from django.http import HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.utils.http import urlencode
from django.utils.translation import gettext, ngettext
from django.views.decorators.http import require_POST
from django.views.generic import DetailView, ListView, TemplateView, View

from bpp.models import Autor, Tytul, Uczelnia
from bpp.util import zaloguj_polkniety_wyjatek
from bpp.util.uczelnia_scope import scope_autor_do_uczelni
from bpp.wersjonowanie import (
    zarejestruj_utworzenie,
    zmiana_rekordu,
    zmiany_rekordow,
)
from import_common.core import matchuj_autora
from pbn_api.models import Scientist
from pbn_downloader_app.freshness import is_pbn_people_data_fresh
from pbn_integrator.kosz import pomin_jesli_koliduje

from .core import get_cache_status
from .models import CachedScientistMatch, DoNotRemind, MatchCacheRebuildOperation

logger = logging.getLogger(__name__)


def _komunikat_inny_profil(autor):
    """Opis konfliktu: autor BPP ma już przypisany inny profil PBN (FD 716)."""
    return gettext(
        "autor %(autor)s ma już przypisany inny profil PBN "
        "(%(pbn_uid)s). Jeżeli to ta sama osoba, w PBN istnieje "
        "zdublowany profil — zgłoś do PBN jego scalenie, a ten profil pomiń "
        "przyciskiem „Ignoruj”. Jeżeli to inna osoba, użyj „Utwórz w BPP”."
    ) % {"autor": autor, "pbn_uid": autor.pbn_uid_id}


def _autorzy_dla(request):
    """Autorzy, których ``request.user`` może powiązać z naukowcem PBN.

    Superużytkownik — wszyscy. Pozostali — w instalacji wielouczelnianej
    tylko autorzy związani (obecnie lub historycznie) z uczelnią bieżącego
    hosta, spójnie z zawężeniem w ``AutorAdmin``. W instalacji z jedną
    uczelnią bez zawężenia.
    """
    qs = Autor.objects.all()
    if request.user.is_superuser:
        return qs
    return scope_autor_do_uczelni(qs, Uczelnia.objects.get_for_request(request))


@method_decorator(staff_member_required, name="dispatch")
class ImporterAutorowPBNView(ListView):
    """Main view for matching PBN Scientists to BPP Autors"""

    template_name = "importer_autorow_pbn/main.html"
    context_object_name = "scientists"
    paginate_by = 50

    def dispatch(self, request, *args, **kwargs):
        """Check cache validity before processing the request"""
        is_valid, _, message = get_cache_status()
        if not is_valid:
            messages.warning(
                request,
                gettext(
                    "Cache dopasowań jest nieaktualny: %(powod)s. "
                    "Proszę przebudować cache przed kontynuowaniem."
                )
                % {"powod": message},
            )
            return HttpResponseRedirect(reverse("importer_autorow_pbn:rebuild"))
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        """Get Scientists without BPP equivalents, excluding ignored ones"""
        # Get all mongoIds from Autor table where pbn_uid_id is not null
        bpp_autor_pbn_uids = set(
            Autor.objects.exclude(pbn_uid_id__isnull=True).values_list(
                "pbn_uid_id", flat=True
            )
        )

        # Get ignored scientist IDs
        ignored_scientist_ids = DoNotRemind.objects.values_list(
            "scientist_id", flat=True
        )

        # Get Scientists from institution API that are not in BPP and not ignored
        queryset = (
            Scientist.objects.filter(from_institution_api=True)
            .exclude(mongoId__in=bpp_autor_pbn_uids)
            .exclude(mongoId__in=ignored_scientist_ids)
        )

        # Filter: only scientists from our institution (DEFAULT: ON)
        # When "pokaz_wszystkich" param is set to "1", show all
        pokaz_wszystkich = self.request.GET.get("pokaz_wszystkich", "0")
        if pokaz_wszystkich != "1":
            # Uczelnia z requestu (multi-hosted): filtr po pbn_uid „naszej"
            # uczelni musi dotyczyć uczelni bieżącego hosta, nie pierwszej
            # z brzegu (get_default).
            uczelnia = Uczelnia.objects.get_for_request(self.request)
            if uczelnia and uczelnia.pbn_uid_id:
                # Zatrudnienie w bieżącej wersji (``current: true``), która
                # nie musi być pierwsza na liście wersji.
                from pbn_integrator.utils.jednostka_domyslna import (
                    q_zatrudniony_w,
                )

                queryset = queryset.filter(q_zatrudniony_w(uczelnia.pbn_uid_id))

        # Search functionality
        query = self.request.GET.get("q", "")
        if query:
            queryset = queryset.filter(
                models.Q(lastName__icontains=query)
                | models.Q(name__icontains=query)
                | models.Q(orcid__icontains=query)
            )

        return queryset.order_by("lastName", "name")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["query"] = self.request.GET.get("q", "")
        context["pokaz_wszystkich"] = self.request.GET.get("pokaz_wszystkich", "0")

        # Get scientist IDs on current page for batch cache lookup
        scientist_ids = [s.pk for s in context["scientists"]]

        # Fetch cached matches for current page in one query
        cached_matches = {
            cm.scientist_id: cm.matched_autor
            for cm in CachedScientistMatch.objects.filter(
                scientist_id__in=scientist_ids
            ).select_related("matched_autor", "matched_autor__tytul")
        }

        # Add match suggestions for each scientist from cache
        # Dopasowanie do autora, który ma już INNY profil PBN, nie nadaje się
        # do powiązania (FD 716) — pokazujemy je jako konflikt, nie liczymy.
        # Autor z pbn_uid == ten naukowiec nie wystąpi: taki naukowiec jest
        # odfiltrowany z listy w get_queryset.
        matches_count = 0
        for scientist in context["scientists"]:
            scientist.match_suggestion = cached_matches.get(scientist.pk)
            scientist.match_konflikt = bool(
                scientist.match_suggestion
                and scientist.match_suggestion.pbn_uid_id
                and scientist.match_suggestion.pbn_uid_id != scientist.pk
            )
            scientist.create_url = self._get_create_url(scientist)
            if scientist.match_suggestion and not scientist.match_konflikt:
                matches_count += 1

        # Get total matches using cache (fast COUNT query)
        queryset = self.get_queryset()
        total_unmatched = queryset.count()

        # Count matches from cache for scientists in our queryset
        dopasowania = CachedScientistMatch.objects.filter(
            scientist_id__in=queryset.values_list("mongoId", flat=True),
            matched_autor__isnull=False,
        )
        do_powiazania = dopasowania.filter(matched_autor__pbn_uid_id__isnull=True)
        # Autor dopasowany do kilku profili PBN — „Powiąż wszystkich” go
        # pomija (patrz _bez_wielu_profili_do_autora), więc go nie liczymy.
        wielu_profili = (
            do_powiazania.values("matched_autor")
            .annotate(ile=models.Count("pk"))
            .filter(ile__gt=1)
            .values("matched_autor")
        )
        total_with_matches = do_powiazania.exclude(
            matched_autor__in=wielu_profili
        ).count()
        total_wiele_profili = do_powiazania.filter(
            matched_autor__in=wielu_profili
        ).count()
        total_konflikty = dopasowania.filter(
            matched_autor__pbn_uid_id__isnull=False
        ).count()
        total_bez_dopasowania = (
            total_unmatched - total_with_matches - total_konflikty - total_wiele_profili
        )

        total_ignored = DoNotRemind.objects.count()

        # Check PBN people data freshness
        pbn_data_fresh, pbn_stale_message, pbn_last_download = (
            is_pbn_people_data_fresh()
        )

        # Get cache status for display
        cache_is_valid, cache_last_computed, _ = get_cache_status()

        context.update(
            {
                "total_unmatched": total_unmatched,
                "total_ignored": total_ignored,
                "matches_count": matches_count,  # Matches on current page
                "total_with_matches": total_with_matches,  # Total matches across all pages
                "total_konflikty": total_konflikty,
                "total_wiele_profili": total_wiele_profili,
                "total_bez_dopasowania": total_bez_dopasowania,
                "pbn_data_fresh": pbn_data_fresh,
                "pbn_stale_message": pbn_stale_message,
                "pbn_last_download": pbn_last_download,
                "cache_is_valid": cache_is_valid,
                "cache_last_computed": cache_last_computed,
            }
        )

        return context

    def _find_match(self, scientist):
        """Try to find a matching Autor using matchuj_autora"""
        # Extract data from scientist - these are direct model fields
        imiona = scientist.name
        nazwisko = scientist.lastName
        orcid = scientist.orcid

        # Get legacy identifiers from object field if available
        pbn_id = None
        legacy_ids = scientist.value("object", "legacyIdentifiers", return_none=True)
        if legacy_ids:
            pbn_id = legacy_ids[0] if legacy_ids else None

        # Try to match
        autor = matchuj_autora(
            imiona=imiona,
            nazwisko=nazwisko,
            orcid=orcid,
            pbn_id=pbn_id,
            pbn_uid_id=scientist.pk,
        )

        return autor

    def _get_create_url(self, scientist):
        """Generate URL for creating an Autor in BPP admin"""
        params = self._prepare_autor_params(scientist)
        return reverse("admin:bpp_autor_add") + "?" + urlencode(params)

    def _prepare_autor_params(self, scientist):
        """Prepare parameters for creating an Autor in BPP"""
        params = {}

        # Basic data - these are direct model fields
        if scientist.name:
            params["imiona"] = scientist.name

        if scientist.lastName:
            params["nazwisko"] = scientist.lastName

        if scientist.orcid:
            params["orcid"] = scientist.orcid

        # PBN UID
        params["pbn_uid"] = scientist.pk

        # Academic title
        if scientist.qualifications:
            tytul_id = self._get_tytul_id(scientist.qualifications)
            if tytul_id:
                params["tytul"] = tytul_id

        # Employment data
        self._add_employment_params(scientist, params)

        return params

    def _add_employment_params(self, scientist, params):
        """Add employment-related params if available."""
        employment_data = self._get_employment_data(scientist)
        if not employment_data or not employment_data.get("jednostka_id"):
            return

        params["autor_jednostka_set-0-jednostka"] = employment_data["jednostka_id"]
        self._add_date_param(params, employment_data, "od", "rozpoczal_prace")
        self._add_date_param(params, employment_data, "do", "zakonczyl_prace")

        # Set management form data for inline
        params["autor_jednostka_set-TOTAL_FORMS"] = "1"
        params["autor_jednostka_set-INITIAL_FORMS"] = "0"

    def _add_date_param(self, params, employment_data, date_key, param_suffix):
        """Add a date parameter to params if available."""
        if not employment_data.get(date_key):
            return
        try:
            date_obj = datetime.strptime(employment_data[date_key], "%Y-%m-%d")
            params[f"autor_jednostka_set-0-{param_suffix}"] = date_obj.strftime(
                "%Y-%m-%d"
            )
        except Exception:
            zaloguj_polkniety_wyjatek(
                f"Parsowanie daty zatrudnienia z PBN "
                f"(date_key={date_key}, wartość={employment_data.get(date_key)!r})",
                logger=logger,
            )

    def _get_tytul_id(self, qualifications):
        """Get or create Tytul based on qualifications"""
        if not qualifications:
            return None

        try:
            tytul = Tytul.objects.get(skrot=qualifications)
            return tytul.pk
        except Tytul.DoesNotExist:
            # Try to find by name
            try:
                tytul = Tytul.objects.get(nazwa__iexact=qualifications)
                return tytul.pk
            except Tytul.DoesNotExist:
                return None

    def _get_employment_data(self, scientist):
        """Dane zatrudnienia naukowca PBN do utworzenia autora.

        Bierze zatrudnienie w uczelni bieżącego hosta (a gdy go nie ma —
        pierwsze z listy). Jednostka: patrz ``_jednostka_dla_instytucji``.
        """
        from pbn_integrator.utils.jednostka_domyslna import biezace_zatrudnienia

        current_employments = biezace_zatrudnienia(scientist)
        if not current_employments:
            return None

        request = getattr(self, "request", None)
        uczelnia = Uczelnia.objects.get_for_request(request) if request else None
        employment = _wybierz_zatrudnienie(current_employments, uczelnia)

        result = {}
        jednostka = _jednostka_dla_instytucji(employment.get("institutionId"), uczelnia)
        if jednostka is not None:
            result["jednostka_id"] = jednostka.pk

        # PBN podaje daty jako ``from``/``to``; ``startDate``/``endDate`` —
        # dawne klucze, zostawione na wszelki wypadek.
        od = employment.get("from") or employment.get("startDate")
        do = employment.get("to") or employment.get("endDate")
        if od:
            result["od"] = od
        if do:
            result["do"] = do

        return result if result else None


def _wybierz_zatrudnienie(current_employments, uczelnia):
    """Zatrudnienie w ``uczelnia``, a gdy go nie ma — pierwsze z listy."""
    if uczelnia is not None and uczelnia.pbn_uid_id:
        for employment in current_employments:
            if employment.get("institutionId") == uczelnia.pbn_uid_id:
                return employment
    return current_employments[0]


def _jednostka_dla_instytucji(institution_id, uczelnia):
    """Jednostka z „Odpowiednikiem w PBN” równym instytucji zatrudnienia,
    a gdy takiej nie ma — jednostka domyślna uczelni tej instytucji
    (preferowana uczelnia bieżącego hosta). FD 728: PBN nie zna wydziału,
    więc bez tego autor nie dostawał żadnej jednostki."""
    from bpp.models import Jednostka
    from pbn_integrator.utils.jednostka_domyslna import jednostka_domyslna_uczelni

    if not institution_id:
        return None
    # ``Jednostka.pbn_uid`` nie jest unikalne — przy kilku uczelniach
    # najpierw jednostka uczelni bieżącego hosta.
    z_odpowiednikiem = Jednostka.objects.filter(pbn_uid_id=institution_id)
    jednostka = None
    if uczelnia is not None:
        jednostka = z_odpowiednikiem.filter(uczelnia=uczelnia).first()
    if jednostka is None:
        jednostka = z_odpowiednikiem.first()
    if jednostka is not None:
        return jednostka

    uczelnie = list(Uczelnia.objects.filter(pbn_uid_id=institution_id))
    if uczelnia in uczelnie:
        uczelnie = [uczelnia]
    for kandydatka in uczelnie:
        jednostka = jednostka_domyslna_uczelni(kandydatka)
        if jednostka is not None:
            return jednostka
    return None


@login_required
@staff_member_required
@require_POST
def ignore_scientist(request, scientist_id):
    """AJAX endpoint to ignore a scientist permanently"""
    scientist = get_object_or_404(Scientist, pk=scientist_id)

    # Check if already ignored
    if DoNotRemind.objects.filter(scientist=scientist).exists():
        return JsonResponse({"status": "already_ignored"})

    # Create DoNotRemind entry
    reason = request.POST.get("reason", "")
    DoNotRemind.objects.create(
        scientist=scientist, ignored_by=request.user, reason=reason
    )

    return JsonResponse({"status": "success"})


@login_required
@staff_member_required
@require_POST
def link_scientist(request, scientist_id):
    """AJAX endpoint to link a scientist to an existing Autor"""
    scientist = get_object_or_404(Scientist, pk=scientist_id)
    autor_id = request.POST.get("autor_id")

    if not autor_id:
        return JsonResponse(
            {
                "status": "error",
                "message": gettext("Nie podano autora do powiązania."),
            }
        )

    try:
        autor = _autorzy_dla(request).get(pk=autor_id)
    except (Autor.DoesNotExist, ValueError):
        return JsonResponse(
            {"status": "error", "message": gettext("Nie znaleziono autora.")}
        )

    # Check if autor already has a different PBN UID
    if autor.pbn_uid_id and autor.pbn_uid_id != scientist_id:
        return JsonResponse(
            {
                "status": "error",
                "message": gettext("Nie można powiązać: %(powod)s")
                % {"powod": _komunikat_inny_profil(autor)},
            }
        )

    # Link the scientist to autor (z wpisem w historii autora)
    with (
        transaction.atomic(),
        zmiana_rekordu(
            request.user,
            autor,
            f"Powiązano z naukowcem PBN {scientist_id} (importer autorów PBN).",
        ) as zmiana,
    ):
        zmiana.pomin = autor.pbn_uid_id == scientist_id
        autor.pbn_uid_id = scientist_id
        autor.save()

    messages.success(
        request,
        gettext("Pomyślnie powiązano naukowca PBN %(naukowiec)s z autorem %(autor)s")
        % {"naukowiec": scientist, "autor": autor},
    )

    return JsonResponse({"status": "success"})


def _bez_wielu_profili_do_autora(do_powiazania, errors):
    """Odrzuca pary, w których kilka profili PBN pasuje do jednego autora.

    Np. zdublowany profil tej samej osoby (FD 716): nie wiemy, który jest
    właściwy, więc żadnego nie wiążemy — inaczej autor po cichu dostałby
    profil, który przyszedł ostatni. Pojedyncze „Powiąż” zostaje do decyzji
    człowieka. Komunikat dopisuje do ``errors``.
    """
    profile_autora = {}
    for scientist, autor in do_powiazania:
        profile_autora.setdefault(autor.pk, []).append((scientist, autor))
    wynik = []
    for pary in profile_autora.values():
        if len(pary) == 1:
            wynik.append(pary[0])
            continue
        profile = ", ".join(s.pk for s, _ in pary)
        errors.append(
            gettext(
                "Pominięto autora %(autor)s: dopasowano do niego kilka profili "
                "PBN (%(profile)s). Wybierz właściwy przyciskiem „Powiąż” "
                "przy jednym z nich."
            )
            % {"autor": pary[0][1], "profile": profile}
        )
    return wynik


@login_required
@staff_member_required
@require_POST
def link_all_scientists(request):
    """AJAX endpoint to link all scientists with matches to their Autors"""
    view = ImporterAutorowPBNView()
    view.request = request

    # Get all unmatched scientists
    scientists = view.get_queryset()
    scientist_ids = list(scientists.values_list("mongoId", flat=True))

    # Get cached matches in one query
    cached_matches = {
        cm.scientist_id: cm.matched_autor
        for cm in CachedScientistMatch.objects.filter(
            scientist_id__in=scientist_ids, matched_autor__isnull=False
        ).select_related("matched_autor", "matched_autor__tytul")
    }

    linked_count = 0
    errors = []

    dozwoleni = None
    if not request.user.is_superuser:
        dozwoleni = set(
            _autorzy_dla(request)
            .filter(pk__in=[a.pk for a in cached_matches.values()])
            .values_list("pk", flat=True)
        )

    do_powiazania = []
    konflikty = []
    for scientist in scientists:
        # Get match from cache
        autor = cached_matches.get(scientist.pk)
        if autor:
            if dozwoleni is not None and autor.pk not in dozwoleni:
                errors.append(
                    gettext("%(naukowiec)s - autor spoza bieżącej uczelni")
                    % {"naukowiec": scientist}
                )
                continue
            # Check if autor already has a different PBN UID
            if autor.pbn_uid_id and autor.pbn_uid_id != scientist.pk:
                konflikty.append(
                    gettext("%(naukowiec)s (autor %(autor)s: %(pbn_uid)s)")
                    % {
                        "naukowiec": scientist,
                        "autor": autor,
                        "pbn_uid": autor.pbn_uid_id,
                    }
                )
                continue
            do_powiazania.append((scientist, autor))

    do_powiazania = _bez_wielu_profili_do_autora(do_powiazania, errors)

    # Historia autorów hurtowo: wersje początkowe przed zmianą, potem wersja
    # i wpis LogEntry dla każdego faktycznie zmienionego autora.
    zmieniani = [a.pk for s, a in do_powiazania if a.pbn_uid_id != s.pk]
    with (
        transaction.atomic(),
        zmiany_rekordow(
            request.user,
            Autor,
            zmieniani,
            "Powiązano z naukowcem PBN (importer autorów PBN, powiąż wszystkich).",
        ),
    ):
        for scientist, autor in do_powiazania:
            # Link the scientist to autor
            autor.pbn_uid_id = scientist.pk
            autor.save()
            linked_count += 1

    if konflikty:
        # Jedna linia zbiorcza zamiast porady przy każdym naukowcu (FD 716);
        # te same przypadki lista importera pokazuje osobno, z opisem.
        errors.append(
            ngettext(
                "Pominięto %(liczba)s naukowca dopasowanego do autora, który "
                "ma już przypisany inny profil PBN (opis przy każdym na liście): "
                "%(lista)s",
                "Pominięto %(liczba)s naukowców dopasowanych do autora, który "
                "ma już przypisany inny profil PBN (opis przy każdym na liście): "
                "%(lista)s",
                len(konflikty),
            )
            % {"liczba": len(konflikty), "lista": "; ".join(konflikty)}
        )

    if linked_count > 0:
        messages.success(
            request,
            ngettext(
                "Pomyślnie powiązano %(liczba)s naukowca PBN z autorem BPP",
                "Pomyślnie powiązano %(liczba)s naukowców PBN z autorami BPP",
                linked_count,
            )
            % {"liczba": linked_count},
        )

    return JsonResponse(
        {"status": "success", "linked_count": linked_count, "errors": errors}
    )


def _prepare_autor_data(scientist, view):
    """Prepare base data dict for creating an Autor."""
    autor_data = {
        "imiona": scientist.name or "",
        "nazwisko": scientist.lastName or "",
        "pbn_uid_id": scientist.pk,
    }

    if scientist.orcid:
        autor_data["orcid"] = scientist.orcid

    if scientist.qualifications:
        tytul_id = view._get_tytul_id(scientist.qualifications)
        if tytul_id:
            autor_data["tytul_id"] = tytul_id

    return autor_data


def _create_autor_jednostka(autor, employment_data):
    """Create Autor_Jednostka if employment data is available."""
    if not employment_data or not employment_data.get("jednostka_id"):
        return

    from bpp.models import Autor_Jednostka

    aj_data = {
        "autor": autor,
        "jednostka_id": employment_data["jednostka_id"],
    }

    for date_key, field_name in [("od", "rozpoczal_prace"), ("do", "zakonczyl_prace")]:
        if employment_data.get(date_key):
            try:
                aj_data[field_name] = datetime.strptime(
                    employment_data[date_key], "%Y-%m-%d"
                ).date()
            except Exception:
                zaloguj_polkniety_wyjatek(
                    f"Parsowanie daty zatrudnienia z PBN przy tworzeniu "
                    f"Autor_Jednostka (date_key={date_key}, "
                    f"wartość={employment_data.get(date_key)!r})",
                    logger=logger,
                )

    Autor_Jednostka.objects.create(**aj_data)


@login_required
@staff_member_required
@require_POST
def create_all_unmatched_scientists(request):
    """AJAX endpoint to create all scientists without matches as new Autors"""

    view = ImporterAutorowPBNView()
    view.request = request

    scientists = view.get_queryset()
    scientist_ids = list(scientists.values_list("mongoId", flat=True))

    # Get cached matches - we only want to create authors for those WITHOUT matches
    scientists_with_matches = set(
        CachedScientistMatch.objects.filter(
            scientist_id__in=scientist_ids, matched_autor__isnull=False
        ).values_list("scientist_id", flat=True)
    )

    created_count = 0
    errors = []

    with transaction.atomic():
        for scientist in scientists:
            # Skip if has a match in cache
            if scientist.pk in scientists_with_matches:
                continue

            try:
                autor_data = _prepare_autor_data(scientist, view)
                # Unikalna wartość autora z KOSZA → pomiń i zgłoś (nie
                # tworzymy duplikatu, nie wskrzeszamy).
                if pomin_jesli_koliduje(
                    Autor,
                    "importer_autorow_pbn",
                    f"naukowiec {scientist.pk}",
                    **autor_data,
                ):
                    errors.append(
                        gettext(
                            "%(naukowiec)s - pominięto: pasujący autor jest w koszu"
                        )
                        % {"naukowiec": scientist}
                    )
                    continue
                autor = Autor.objects.create(**autor_data)
                employment_data = view._get_employment_data(scientist)
                _create_autor_jednostka(autor, employment_data)
                # ``aktualna_jednostka`` ustawia trigger — wersja w historii
                # ma ją już zawierać.
                autor.refresh_from_db()
                zarejestruj_utworzenie(
                    request.user,
                    autor,
                    f"Utworzono z naukowca PBN {scientist.pk} (importer autorów PBN).",
                )
                created_count += 1
            except Exception:
                # Loguj pełne szczegóły do monitoringu i logu (standard dev), ale
                # NIGDY nie wyciekaj surowego tekstu wyjątku do klienta (hardening
                # brancha — bez str(e) w komunikacie).
                zaloguj_polkniety_wyjatek(
                    f"Tworzenie nowego Autora z niezmatchowanego naukowca PBN "
                    f"(scientist={scientist}, mongoId={scientist.pk})",
                    logger=logger,
                    do_monitoringu=True,
                )
                errors.append(
                    gettext(
                        "%(naukowiec)s - błąd podczas tworzenia autora "
                        "(szczegóły przekazano administratorowi)"
                    )
                    % {"naukowiec": scientist}
                )

    if created_count > 0:
        messages.success(
            request,
            ngettext(
                "Pomyślnie utworzono %(liczba)s nowego autora w BPP",
                "Pomyślnie utworzono %(liczba)s nowych autorów w BPP",
                created_count,
            )
            % {"liczba": created_count},
        )

    return JsonResponse(
        {"status": "success", "created_count": created_count, "errors": errors}
    )


# ============================================================================
# Cache Rebuild Views
# ============================================================================


@method_decorator(staff_member_required, name="dispatch")
class CacheRebuildView(TemplateView):
    """View for the cache rebuild page with progress tracking"""

    template_name = "importer_autorow_pbn/rebuild_cache.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        # Check cache status
        is_valid, last_computed, message = get_cache_status()
        context["cache_is_valid"] = is_valid
        context["cache_last_computed"] = last_computed
        context["cache_message"] = message

        # Check for running operation
        running_operation = MatchCacheRebuildOperation.objects.filter(
            started_on__isnull=False, finished_on__isnull=True
        ).first()
        context["running_operation"] = running_operation

        # Get last completed operation
        last_operation = (
            MatchCacheRebuildOperation.objects.filter(finished_on__isnull=False)
            .order_by("-finished_on")
            .first()
        )
        context["last_operation"] = last_operation

        return context


@method_decorator(staff_member_required, name="dispatch")
class StartCacheRebuildView(View):
    """View to start a cache rebuild operation"""

    def post(self, request):
        # Check if there's already a running operation
        running = MatchCacheRebuildOperation.objects.filter(
            started_on__isnull=False, finished_on__isnull=True
        ).exists()

        if running:
            messages.warning(request, gettext("Przebudowa cache jest już w toku."))
            return HttpResponseRedirect(reverse("importer_autorow_pbn:rebuild"))

        # Create new operation
        operation = MatchCacheRebuildOperation.objects.create(owner=request.user)

        # Schedule the task
        from django.db import transaction as db_transaction

        from .tasks import rebuild_match_cache_task

        db_transaction.on_commit(
            lambda: rebuild_match_cache_task.delay(str(operation.pk))
        )

        messages.info(request, gettext("Rozpoczęto przebudowę cache'u dopasowań."))
        return HttpResponseRedirect(
            reverse("importer_autorow_pbn:rebuild_status", args=[operation.pk])
        )


@method_decorator(staff_member_required, name="dispatch")
class CacheRebuildStatusView(DetailView):
    """View showing the status of a cache rebuild operation"""

    model = MatchCacheRebuildOperation
    template_name = "importer_autorow_pbn/rebuild_cache_status.html"
    context_object_name = "operation"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["progress_percent"] = self.object.get_progress_percent()
        return context


@method_decorator(staff_member_required, name="dispatch")
class CacheRebuildProgressView(DetailView):
    """
    HTMX partial view returning only the progress section.
    Used for polling updates during cache rebuild.
    """

    model = MatchCacheRebuildOperation
    template_name = "importer_autorow_pbn/_cache_progress.html"
    context_object_name = "operation"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["progress_percent"] = self.object.get_progress_percent()
        return context
