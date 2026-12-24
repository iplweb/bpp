"""Ignored-author management views.

- ``ignore_scientist`` — mark a PBN Scientist as ignored
- ``ignore_autor`` — mark a BPP Autor (no PBN link) as ignored
- ``reset_ignored_scientists`` / ``reset_ignored_autorzy`` — clear lists and
  re-trigger scan
- ``_trigger_rescan_after_reset`` — shared helper for reset endpoints
"""

from django.contrib import messages
from django.shortcuts import redirect
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_http_methods

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.models import Autor
from bpp.permissions import group_required
from pbn_api.models import Scientist
from pbn_downloader_app.freshness import is_pbn_people_data_fresh

from ..models import IgnoredAuthor, IgnoredScientist
from .helpers import get_running_scan, okres_pk_dla_skanu


@group_required(GR_WPROWADZANIE_DANYCH)
@require_http_methods(["POST"])
def ignore_scientist(request):
    """
    Mark a Scientist (PBN) as ignored in the deduplication process.

    Parameters:
    - scientist_id: ID of the Scientist to ignore
    - reason: Optional reason for ignoring (from POST)
    """
    scientist_id = request.POST.get("scientist_id")
    reason = request.POST.get("reason", "")

    if not scientist_id:
        messages.error(
            request,
            _("Brak wymaganego parametru: %(parametr)s") % {"parametr": "scientist_id"},
        )
        return redirect("deduplikator_autorow:duplicate_authors")

    try:
        scientist = Scientist.objects.get(pk=scientist_id)

        # Check if already ignored
        if IgnoredScientist.objects.filter(scientist=scientist).exists():
            messages.warning(
                request,
                _("Autor %(autor)s jest już oznaczony jako ignorowany.")
                % {"autor": scientist},
            )
        else:
            # Get the BPP author if available
            autor = None
            if hasattr(scientist, "rekord_w_bpp"):
                autor = scientist.rekord_w_bpp

            IgnoredScientist.objects.create(
                scientist=scientist, autor=autor, reason=reason, created_by=request.user
            )
            messages.success(
                request,
                _("Autor %(autor)s został oznaczony jako ignorowany.")
                % {"autor": scientist},
            )

        return redirect("deduplikator_autorow:duplicate_authors")

    except Scientist.DoesNotExist:
        messages.error(
            request,
            _("Nie znaleziono Scientist o ID: %(id)s") % {"id": scientist_id},
        )
        return redirect("deduplikator_autorow:duplicate_authors")
    except Exception as e:
        messages.error(
            request,
            _("Błąd podczas ignorowania autora: %(blad)s") % {"blad": str(e)},
        )
        return redirect("deduplikator_autorow:duplicate_authors")


@group_required(GR_WPROWADZANIE_DANYCH)
@require_http_methods(["POST"])
def ignore_autor(request):
    """
    Mark a BPP Autor (without PBN-Scientist link) as ignored.

    Parameters:
    - autor_id: ID of the Autor to ignore
    - reason: Optional reason for ignoring (from POST)
    """
    autor_id = request.POST.get("autor_id")
    reason = request.POST.get("reason", "")

    if not autor_id:
        messages.error(
            request,
            _("Brak wymaganego parametru: %(parametr)s") % {"parametr": "autor_id"},
        )
        return redirect("deduplikator_autorow:duplicate_authors")

    try:
        autor = Autor.objects.get(pk=autor_id)

        if IgnoredAuthor.objects.filter(autor=autor).exists():
            messages.warning(
                request,
                _("Autor %(autor)s jest już oznaczony jako ignorowany.")
                % {"autor": autor},
            )
        else:
            IgnoredAuthor.objects.create(
                autor=autor, reason=reason, created_by=request.user
            )
            messages.success(
                request,
                _("Autor %(autor)s został oznaczony jako ignorowany.")
                % {"autor": autor},
            )

        return redirect("deduplikator_autorow:duplicate_authors")

    except Autor.DoesNotExist:
        messages.error(
            request, _("Nie znaleziono autora o ID: %(id)s") % {"id": autor_id}
        )
        return redirect("deduplikator_autorow:duplicate_authors")
    except Exception as e:
        messages.error(
            request,
            _("Błąd podczas ignorowania autora: %(blad)s") % {"blad": str(e)},
        )
        return redirect("deduplikator_autorow:duplicate_authors")


def _trigger_rescan_after_reset(request, reset_label):
    """Próbuje uruchomić nowe skanowanie po resecie list ignorowanych/nie-duplikatów.

    Reset zmienia zbiór wykluczeń, więc cache kandydatów (DuplicateCandidate)
    przestaje być spójny z tym, co użytkownik widzi w UI. Bez rescanu mogą
    pojawiać się duplikaty, które po reset-cie powinny zniknąć (lub odwrotnie:
    brakować takich, które wcześniej były ignorowane). Wywołujemy delay()
    w trybie best-effort — jeżeli scan już biegnie, informujemy użytkownika
    ale nie blokujemy operacji resetu. Stare dane PBN pokazujemy jako
    ostrzeżenie, ale skan nadal może wystartować.
    """
    from ..tasks import scan_for_duplicates

    if get_running_scan():
        messages.info(
            request,
            _(
                "%(reset)s. Skanowanie duplikatów jest już w trakcie — "
                "wyniki uwzględnią reset po jego zakończeniu."
            )
            % {"reset": reset_label},
        )
        return

    pbn_data_fresh, pbn_stale_message, _ostatnie = is_pbn_people_data_fresh()
    if not pbn_data_fresh:
        messages.warning(
            request,
            _(
                "%(reset)s. Uruchamiasz skanowanie na nieaktualnych danych PBN "
                "(%(powod)s); wyniki mogą być nieaktualne."
            )
            % {"reset": reset_label, "powod": pbn_stale_message},
        )

    scan_for_duplicates.delay(
        user_id=request.user.pk, okres_pk=okres_pk_dla_skanu(request)
    )
    messages.success(
        request,
        _(
            "%(reset)s. Uruchomiono nowe skanowanie duplikatów w tle — "
            "odśwież stronę za chwilę, aby zobaczyć postęp."
        )
        % {"reset": reset_label},
    )


@group_required(GR_WPROWADZANIE_DANYCH)
@require_http_methods(["POST"])
def reset_ignored_scientists(request):
    """Remove all IgnoredScientist (PBN) markings and re-trigger scan."""
    count = IgnoredScientist.objects.count()
    IgnoredScientist.objects.all().delete()
    _trigger_rescan_after_reset(
        request,
        ngettext(
            "Zresetowano %(count)s ignorowanego autora (PBN)",
            "Zresetowano %(count)s ignorowanych autorów (PBN)",
            count,
        )
        % {"count": count},
    )
    return redirect("deduplikator_autorow:duplicate_authors")


@group_required(GR_WPROWADZANIE_DANYCH)
@require_http_methods(["POST"])
def reset_ignored_autorzy(request):
    """Remove all IgnoredAuthor (BPP) markings and re-trigger scan."""
    count = IgnoredAuthor.objects.count()
    IgnoredAuthor.objects.all().delete()
    _trigger_rescan_after_reset(
        request,
        ngettext(
            "Zresetowano %(count)s ignorowanego autora (BPP)",
            "Zresetowano %(count)s ignorowanych autorów (BPP)",
            count,
        )
        % {"count": count},
    )
    return redirect("deduplikator_autorow:duplicate_authors")
