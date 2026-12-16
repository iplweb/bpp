"""Merge & delete-author views.

``scal_autorow_view`` performs the actual merge of two authors;
``delete_author`` removes an author when they have no publications.
"""

import sys
import traceback
from datetime import timedelta

from django.contrib import messages
from django.contrib.contenttypes.models import ContentType
from django.http import JsonResponse
from django.shortcuts import redirect
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.models import Autor, Uczelnia
from bpp.models.cache import Rekord
from bpp.models.soft_delete_log import SoftDeleteLog
from bpp.zglaszanie_bledow import capture_exception

from ..models import LogScalania
from ..utils import scal_autora
from ..utils.merge import BLAD_SCALANIA_Z_SAMYM_SOBA
from .helpers import _read_param, _resolve_autor_id, group_required

PODPOWIEDZ_NIEAKTUALNA_LISTA = (
    "Lista duplikatów jest nieaktualna. Odśwież stronę, a jeśli ta para "
    "nadal się pojawia, kliknij „Uruchom nowe skanowanie”, żeby wygenerować "
    "listę duplikatów od nowa."
)


def _opis_brakujacego_autora(autor_id):
    """Wyjaśnij operatorowi, co się stało z autorem, którego już nie ma.

    Najczęściej to autor scalony wcześniej (jest w koszu i ma wpis
    w ``LogScalania``) — wtedy mówimy z kim, kiedy i kto scalał.
    """
    husk = Autor.deleted_objects.filter(pk=autor_id).first()
    if husk is None:
        return f"Nie znaleziono autora o ID {autor_id}."

    # Tylko wpis z tego samego scalenia, co OSTATNIE usunięcie: autor mógł
    # być przywrócony z kosza i usunięty ponownie już bez scalania — wtedy
    # wpisy sprzed przywrócenia nie tłumaczą obecnego usunięcia. Wpis
    # zbiorczy powstaje tuż po ``delete()``, stąd zapas w górę.
    logi = LogScalania.objects.filter(
        duplicate_autor_id=husk.pk,
        main_autor__isnull=False,
        created_on__lte=husk.deleted_at + timedelta(minutes=5),
    )
    ostatnie_przywrocenie = (
        SoftDeleteLog.objects.filter(
            content_type=ContentType.objects.get_for_model(Autor),
            object_id=husk.pk,
            akcja=SoftDeleteLog.Akcja.RESTORE,
        )
        .order_by("-timestamp")
        .values_list("timestamp", flat=True)
        .first()
    )
    if ostatnie_przywrocenie is not None:
        logi = logi.filter(created_on__gt=ostatnie_przywrocenie)
    log = (
        logi.select_related("main_autor", "created_by").order_by("-created_on").first()
    )
    if log is None:
        kiedy = timezone.localtime(husk.deleted_at).strftime("%Y-%m-%d %H:%M")
        return f"Autor „{husk}” (ID {husk.pk}) jest w koszu (usunięty {kiedy})."

    kiedy = timezone.localtime(log.created_on).strftime("%Y-%m-%d %H:%M")
    return (
        f"Autor „{husk}” (ID {husk.pk}) został już scalony z autorem "
        f"„{log.main_autor}” (ID {log.main_autor.pk}) {kiedy}, "
        f"scalał: {log.created_by}."
    )


@group_required(GR_WPROWADZANIE_DANYCH)
@require_POST
def scal_autorow_view(request):
    """
    Widok do scalania autorów automatycznie.

    Przyjmuje wyłącznie POST z tokenem CSRF, parametry (warianty):
    - main_autor_id / duplicate_autor_id: ID autorów BPP (preferowane)
    - main_scientist_id / duplicate_scientist_id: ID Scientist z PBN
      (mapowane do Autor przez rekord_w_bpp; backwards-compat)
    - skip_pbn: Opcjonalnie, jeśli true nie wysyła publikacji do PBN
    - candidate_id: ignorowany (zgodność wstecz) — ``scal_autora`` sam oznacza
      wszystkie oczekujące pary (główny, duplikat) jako scalone
    - auto_assign_discipline: Opcjonalnie, jeśli true przypisuje główną dyscyplinę
    - use_subdiscipline: Opcjonalnie, jeśli true używa subdyscypliny jako dyscypliny

    Zwraca wynik operacji w formacie JSON.
    """

    skip_pbn = (_read_param(request, "skip_pbn") or "false").lower() == "true"
    auto_assign_discipline = (
        _read_param(request, "auto_assign_discipline") or "false"
    ).lower() == "true"
    use_subdiscipline = (
        _read_param(request, "use_subdiscipline") or "false"
    ).lower() == "true"

    main_autor_id = _resolve_autor_id(request, "main_autor_id", "main_scientist_id")
    duplicate_autor_id = _resolve_autor_id(
        request, "duplicate_autor_id", "duplicate_scientist_id"
    )

    if not main_autor_id or not duplicate_autor_id:
        # Sygnalizujemy do monitoringu — to nie powinno się zdarzać przy poprawnym
        # wywołaniu z UI; raczej oznacza błąd JS-a lub niespójne dane (np.
        # scientist_id wskazujący na rekord, którego rekord_w_bpp == None).
        try:
            raise ValueError(
                "scal_autorow_view: missing required params after resolution. "
                f"POST_keys={list(request.POST.keys())} "
                f"resolved main={main_autor_id} duplicate={duplicate_autor_id}"
            )
        except ValueError:
            traceback.print_exc()
            capture_exception(sys.exc_info())
        return JsonResponse(
            {
                "success": False,
                "error": (
                    "Brak wymaganych parametrów: main_autor_id i duplicate_autor_id"
                ),
            },
            status=400,
        )

    try:
        main_autor = Autor.objects.filter(pk=main_autor_id).first()
        duplicate_autor = Autor.objects.filter(pk=duplicate_autor_id).first()
        if main_autor is None or duplicate_autor is None:
            # Przewidziana sytuacja, nie awaria: lista duplikatów jest
            # nieaktualna (autora scalono w innej karcie / przez inną osobę).
            # Dlatego bez zgłoszenia do monitoringu (GlitchTip BPP-52).
            bledy = [
                _opis_brakujacego_autora(pk)
                for pk, autor in (
                    (main_autor_id, main_autor),
                    (duplicate_autor_id, duplicate_autor),
                )
                if autor is None
            ]
            return JsonResponse(
                {
                    "success": False,
                    "error": "\n".join(bledy) + "\n\n" + PODPOWIEDZ_NIEAKTUALNA_LISTA,
                },
                status=404,
            )

        if main_autor.pk == duplicate_autor.pk:
            return JsonResponse(
                {"success": False, "error": BLAD_SCALANIA_Z_SAMYM_SOBA},
                status=400,
            )

        result = scal_autora(
            main_autor,
            duplicate_autor,
            request.user,
            skip_pbn=skip_pbn,
            auto_assign_discipline=auto_assign_discipline,
            use_subdiscipline=use_subdiscipline,
            # Multi-hosted: wpisy kolejki PBN niosą uczelnię z requestu,
            # inaczej wysyłka w tle nie wie, do którego PBN-a wysłać (#5359).
            uczelnia=Uczelnia.objects.get_for_request(request),
        )

        return JsonResponse({"success": result.get("success", False), "result": result})
    except NotImplementedError as e:
        return JsonResponse({"success": False, "error": str(e)}, status=501)
    except Exception:
        traceback.print_exc()
        capture_exception(sys.exc_info())
        return JsonResponse(
            {
                "success": False,
                "error": "Wystąpił wewnętrzny błąd podczas scalania autorów.",
            },
            status=500,
        )


@group_required(GR_WPROWADZANIE_DANYCH)
@require_http_methods(["POST"])
def delete_author(request):
    """
    Widok do usuwania autora (tylko jeśli nie ma publikacji).
    """
    author_id = request.POST.get("author_id")

    if not author_id:
        messages.error(request, "Brak wymaganego parametru: author_id")
        return redirect("deduplikator_autorow:duplicate_authors")

    try:
        # Sprawdź czy autor istnieje
        autor = Autor.objects.get(pk=author_id)

        # Sprawdź czy autor ma publikacje
        publikacje_count = Rekord.objects.prace_autora(autor).count()

        if publikacje_count > 0:
            messages.error(
                request,
                f"Nie można usunąć autora {autor} - ma {publikacje_count} publikacji.",
            )
        else:
            # Usuń autora
            autor_name = str(autor)
            autor.delete()
            messages.success(
                request, f"Usunięto autora {autor_name} (brak publikacji)."
            )

    except Autor.DoesNotExist:
        messages.error(request, "Nie znaleziono autora o podanym ID.")
    except Exception as e:
        messages.error(request, f"Błąd podczas usuwania autora: {str(e)}")

    return redirect("deduplikator_autorow:duplicate_authors")
