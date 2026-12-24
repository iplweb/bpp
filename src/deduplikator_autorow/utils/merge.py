"""
Funkcje scalania duplikatów autorów.
"""

import logging
import sys
import traceback
from collections import defaultdict

from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.utils.translation import gettext_noop

from bpp.models import Autor
from bpp.models.soft_delete import manager_z_koszem, operacja_kosza
from bpp.util import zaloguj_polkniety_wyjatek
from bpp.wersjonowanie import (
    zarejestruj_usuniecie,
    zmiana_rekordu,
    zmiany_rekordow,
)
from bpp.zglaszanie_bledow import capture_exception

from .analysis import analiza_duplikatow

logger = logging.getLogger(__name__)


class KonfliktScalania(Exception):
    """Scalania nie da się wykonać z powodu danych, nie z powodu awarii.

    Wydzielone z ``Exception``, żeby ``scal_autora`` mogło odróżnić „operator
    poprosił o coś sprzecznego" od „coś się zepsuło": to pierwsze wraca jako
    czytelny komunikat i NIE trafia do Rollbara.
    """


def _w_koszu(obiekt):
    """``True``, gdy obiekt jest soft-skasowany.

    ``getattr`` z fallbackiem, bo scalanie przechodzi też przez modele spoza
    soft-delete (jak ``wiersze_do_transferu``).
    """
    return getattr(obiekt, "deleted_at", None) is not None


def _dodaj_do_kolejki_pbn(rekord, user, uczelnia, results):
    """Dodaj przemapowany rekord do kolejki eksportu PBN.

    Wpis niesie uczelnię (multi-hosted: wysyłka w tle musi wiedzieć, do
    którego PBN-a wysłać — Rollbar #5359). ``sprobuj_utowrzyc_wpis`` zamiast
    surowego ``create``: rekord już aktywnie czekający w kolejce łamał
    częściowy unikat (jeden aktywny wpis na rekord i uczelnię) i ``IntegrityError``
    wywracał całe scalanie. Taki rekord i tak zostanie wysłany (z aktualnymi
    danymi, czytanymi w chwili wysyłki), więc tylko ostrzegamy.
    """
    from pbn_api.exceptions import AlreadyEnqueuedError
    from pbn_export_queue.models import PBN_Export_Queue

    try:
        PBN_Export_Queue.objects.sprobuj_utworzyc_wpisy(user, rekord, uczelnia=uczelnia)
    except AlreadyEnqueuedError:
        results["warnings"].append(
            f"Publikacja {rekord} jest już w kolejce eksportu do PBN — "
            "nie dodano ponownie."
        )
        return
    results["publications_queued_for_pbn"].append(str(rekord))


def _assign_discipline_if_missing(
    autor_record, glowny_autor, rok, auto_assign_discipline, use_subdiscipline, warnings
):
    """
    Przypisuje dyscyplinę do rekordu autora publikacji jeśli brakuje.

    Args:
        autor_record: Rekord autor-publikacja (np. Wydawnictwo_Ciagle_Autor)
        glowny_autor: Główny autor
        rok: Rok publikacji
        auto_assign_discipline: Czy przypisać główną dyscyplinę
        use_subdiscipline: Czy użyć subdyscypliny jako dyscypliny
        warnings: Lista ostrzeżeń do uzupełnienia

    Returns:
        bool: True jeśli przypisano dyscyplinę, False w przeciwnym razie
    """
    from bpp.models import Autor_Dyscyplina

    if autor_record.dyscyplina_naukowa or not rok:
        return False

    if auto_assign_discipline:
        autor_dyscyplina = Autor_Dyscyplina.objects.filter(
            autor=glowny_autor, rok=rok
        ).first()
        if autor_dyscyplina and autor_dyscyplina.dyscyplina_naukowa:
            autor_record.dyscyplina_naukowa = autor_dyscyplina.dyscyplina_naukowa
            return True
        else:
            warnings.append(f"Brak dyscypliny głównego autora dla roku {rok}")

    elif use_subdiscipline:
        autor_dyscyplina = Autor_Dyscyplina.objects.filter(
            autor=glowny_autor, rok=rok, subdyscyplina_naukowa__isnull=False
        ).first()
        if autor_dyscyplina and autor_dyscyplina.subdyscyplina_naukowa:
            autor_record.dyscyplina_naukowa = autor_dyscyplina.subdyscyplina_naukowa
            return True
        else:
            warnings.append(f"Brak subdyscypliny głównego autora dla roku {rok}")

    return False


def _transfer_disciplines(glowny_autor, autor_duplikat, user, log_ctx, results):
    """
    Kopiuje przypisania dyscyplin (Autor_Dyscyplina) z duplikatu na głównego
    autora — tylko te, których główny autor jeszcze nie posiada dla danego roku
    i dyscypliny. Każdy transfer jest logowany w LogScalania.
    """
    from bpp.models import Autor_Dyscyplina
    from deduplikator_autorow.models import LogScalania

    for dup_disc in Autor_Dyscyplina.objects.filter(autor=autor_duplikat):
        # Check if main author already has this discipline for this year
        existing = Autor_Dyscyplina.objects.filter(
            autor=glowny_autor,
            rok=dup_disc.rok,
            dyscyplina_naukowa=dup_disc.dyscyplina_naukowa,
        ).exists()

        if existing:
            continue

        # Create new discipline record for main author
        new_disc = Autor_Dyscyplina.objects.create(
            autor=glowny_autor,
            rok=dup_disc.rok,
            rodzaj_autora=dup_disc.rodzaj_autora,
            wymiar_etatu=dup_disc.wymiar_etatu,
            dyscyplina_naukowa=dup_disc.dyscyplina_naukowa,
            procent_dyscypliny=dup_disc.procent_dyscypliny,
            subdyscyplina_naukowa=dup_disc.subdyscyplina_naukowa,
            procent_subdyscypliny=dup_disc.procent_subdyscypliny,
        )
        results["disciplines_transferred"].append(
            f"{dup_disc.dyscyplina_naukowa} ({dup_disc.rok})"
        )

        # Log discipline transfer
        LogScalania.objects.create(
            main_autor=glowny_autor,
            content_type=ContentType.objects.get_for_model(Autor_Dyscyplina),
            object_id=new_disc.pk,
            modified_record=new_disc,
            dyscyplina_after=dup_disc.dyscyplina_naukowa,
            operation_type="DISCIPLINE_TRANSFER",
            operation_details=f"Przeniesiono dyscyplinę {dup_disc.dyscyplina_naukowa} "
            f"za rok {dup_disc.rok}",
            created_by=user,
            disciplines_transferred=1,
            **log_ctx,
        )


def _transfer_authorship_record(
    record,
    glowny_autor,
    user,
    skip_pbn,
    auto_assign_discipline,
    use_subdiscipline,
    model_label,
    log_publication,
    log_ctx,
    results,
    uczelnia=None,
):
    """
    Przenosi pojedynczy rekord autorstwa (Wydawnictwo_*_Autor / Patent_Autor)
    z duplikatu na głównego autora.

    Zwraca True jeśli rekord został przemapowany, False jeśli był kolizją z
    istniejącą publikacją głównego autora i został usunięty.
    """
    from bpp.models import Autor_Dyscyplina
    from deduplikator_autorow.models import LogScalania

    model = type(record)

    # Store old discipline before any changes
    old_discipline = record.dyscyplina_naukowa

    # CZY GŁÓWNY AUTOR JUŻ MA TĘ PUBLIKACJĘ — SZUKAMY RAZEM Z KOSZEM
    # (``all_objects``): publikacja w koszu też ma wiersze autorstw, a po
    # ``restore()`` dwa wiersze ``(rekord, glowny, typ)`` złamałyby unique.
    manager = manager_z_koszem(model)
    existing = manager.filter(
        rekord=record.rekord,
        autor=glowny_autor,
        typ_odpowiedzialnosci=record.typ_odpowiedzialnosci,
    ).exists()

    if existing:
        # Main author already has this publication - delete duplicate's record
        results["warnings"].append(
            f"Autor główny już ma publikację {record.rekord} "
            f"z typem odpowiedzialności {record.typ_odpowiedzialnosci}. "
            f"Usunięto duplikat."
        )
        record.delete()
        return False

    # Sprawdź dyscypliny
    rok = record.rekord.rok if record.rekord else None
    if record.dyscyplina_naukowa:
        if (
            rok
            and not Autor_Dyscyplina.objects.filter(
                autor=glowny_autor,
                rok=rok,
                dyscyplina_naukowa=record.dyscyplina_naukowa,
            ).exists()
        ):
            results["warnings"].append(
                f"Autor główny nie ma dyscypliny {record.dyscyplina_naukowa} "
                f"za rok {rok}. Dyscyplina została usunięta z publikacji: "
                f"{record.rekord}"
            )
            record.dyscyplina_naukowa = None

    # Przypisz dyscyplinę jeśli brak i włączona opcja
    _assign_discipline_if_missing(
        record,
        glowny_autor,
        rok,
        auto_assign_discipline,
        use_subdiscipline,
        results["warnings"],
    )

    # Przemapuj autora
    record.autor = glowny_autor
    record.save()

    # Log publication transfer (tylko dla Wydawnictwo_Ciagle_Autor)
    if log_publication:
        LogScalania.objects.create(
            main_autor=glowny_autor,
            content_type=ContentType.objects.get_for_model(record.rekord),
            object_id=record.rekord.pk,
            modified_record=record.rekord,
            dyscyplina_before=old_discipline,
            dyscyplina_after=record.dyscyplina_naukowa,
            operation_type="PUBLICATION_TRANSFER",
            operation_details=f"Przeniesiono publikację: {record.rekord}",
            created_by=user,
            publications_transferred=1,
            warnings=(
                results["warnings"][-1]
                if old_discipline and not record.dyscyplina_naukowa
                else ""
            ),
            **log_ctx,
        )

    # Dodaj do kolejki PBN — ale NIE rekordu z kosza. Kierunek soft-delete jest
    # odwrotny: faza 05 ma oświadczenia z PBN WYCOFYWAĆ, a nie wysyłać tam
    # rzeczy, których w BPP „nie ma". Scalanie kolejkowało wszystko, co
    # przeniosło, łącznie z rekordami skasowanymi wcześniej przez operatora.
    if not skip_pbn and record.rekord and not _w_koszu(record.rekord):
        _dodaj_do_kolejki_pbn(record.rekord, user, uczelnia, results)

    results["updated_records"].append(f"{model_label}: {record.rekord}")
    results["total_updated"] += 1
    return True


def wiersze_do_transferu(model, autor_duplikat):
    """Rekordy duplikatu do przeniesienia — RAZEM Z KOSZEM.

    Scalanie autorów należy do „kategorii B". Gdyby transfer widział tylko
    żywe wiersze, autorstwa (i prace) soft-skasowane zostałyby przy autorze
    duplikacie — a ten po scaleniu ma zniknąć. Powstałyby SIEROTY: wiersze
    w koszu wskazujące na autora, którego już nie ma. W fazie 04 zablokują
    dodatkowo guard PROTECT, więc problem ujawniłby się dopiero tam —
    w miejscu niezwiązanym z przyczyną.

    ``manager_z_koszem``, bo ta sama funkcja obsługuje publikacje
    (``global_objects``), tabele łączące (``all_objects``) i modele spoza
    soft-delete.
    """
    manager = manager_z_koszem(model)
    return manager.filter(autor=autor_duplikat)


def _transfer_osiagniec_artystycznych(glowny_autor, autor_duplikat, results):
    """Przepnij autorstwa osiągnięć artystycznych (FD 697) na głównego autora.

    Gdy obaj są autorami tego samego osiągnięcia, wiersz duplikatu znika
    (zostaje wiersz głównego autora z jego typem i dyscypliną)."""
    from osiagniecia_artystyczne.models import Osiagniecie_Artystyczne_Autor

    for wiersz in Osiagniecie_Artystyczne_Autor.objects.filter(autor=autor_duplikat):
        if Osiagniecie_Artystyczne_Autor.objects.filter(
            rekord_id=wiersz.rekord_id, autor=glowny_autor
        ).exists():
            wiersz.delete()
            continue
        wiersz.autor = glowny_autor
        wiersz.save(update_fields=["autor"])
        results["updated_records"].append(
            f"Osiagniecie_Artystyczne_Autor: {wiersz.rekord}"
        )
        results["total_updated"] += 1


def _transfer_simple_authorship(
    model,
    model_label,
    glowny_autor,
    autor_duplikat,
    user,
    skip_pbn,
    results,
    uczelnia=None,
    opis_konfliktu=None,
):
    """
    Przenosi proste rekordy autorstwa (Praca_Habilitacyjna / Praca_Doktorska),
    gdzie sam obiekt jest publikacją — przemapowuje autora i kolejkuje do PBN.

    ``opis_konfliktu`` podaje się dla modeli, w których autor może mieć tylko
    JEDEN żywy wiersz (habilitacja). Wtedy zderzenie dwóch żywych prac jest
    prawdziwym konfliktem danych i kończy scalanie czytelnym komunikatem,
    zamiast pozwalać bazie rzucić ``IntegrityError``.
    """
    for praca in wiersze_do_transferu(model, autor_duplikat):
        # Kolizja dotyczy WYŁĄCZNIE wierszy żywych — warunkowy unique
        # (`deleted_at IS NULL`) nie obejmuje kosza, więc praca skasowana
        # przechodzi na głównego autora bez przeszkód.
        if (
            opis_konfliktu
            and getattr(praca, "deleted_at", None) is None
            and model.objects.filter(autor=glowny_autor).exists()
        ):
            raise KonfliktScalania(f"Nie można scalić autorów: {opis_konfliktu}.")

        # Przemapuj autora. Praca z kosza jest zamrożona w bazie (trigger
        # kosza) — przepięcie przy scalaniu to świadoma operacja na koszu.
        # Pracę z kosza zmieniamy WYŁĄCZNIE w kolumnie autora (``update``):
        # pełny ``save()`` nieaktualnej instancji nadpisałby inne pola,
        # w tym ``deleted_at``.
        praca.autor = glowny_autor
        if _w_koszu(praca):
            with operacja_kosza():
                model._base_manager.filter(pk=praca.pk).update(autor=glowny_autor)
        else:
            praca.save()

        # Dodaj do kolejki PBN — z pominięciem kosza, jak w
        # `_transfer_authorship_record`.
        if not skip_pbn and not _w_koszu(praca):
            _dodaj_do_kolejki_pbn(praca, user, uczelnia, results)

        results["updated_records"].append(f"{model_label}: {praca}")
        results["total_updated"] += 1


def _prace_autora(autor, authorship_models, simple_models):
    """Klucze prac (rekordów publikacji) ``autor``-a, pogrupowane po modelu
    publikacji: ``{model: {pk, ...}}``."""
    prace = defaultdict(set)
    for _label, model, _log in authorship_models:
        rekord_model = model._meta.get_field("rekord").related_model
        prace[rekord_model].update(
            wiersze_do_transferu(model, autor).values_list("rekord_id", flat=True)
        )
    for _label, model, _opis in simple_models:
        prace[model].update(
            wiersze_do_transferu(model, autor).values_list("pk", flat=True)
        )
    return prace


# Zapisywane po polsku (wynik trafia też do logów); widok tłumaczy je
# przy wyświetlaniu — patrz ``views.merge.BLEDY_DO_TLUMACZENIA``.
BLAD_SCALANIA_Z_SAMYM_SOBA = gettext_noop("Nie można scalić autora z nim samym.")
BLAD_DUPLIKAT_JUZ_W_KOSZU = gettext_noop(
    "Jeden z autorów został w międzyczasie scalony lub usunięty (np. w innej "
    "karcie albo przez inną osobę). Odśwież stronę."
)


def _zablokuj_zywych_autorow(*autorzy):
    """Zablokuj autorów (``FOR UPDATE``) w stałej kolejności PK.

    Zwraca ``False``, gdy któregoś już nie ma albo jest w koszu. Bez tej
    blokady dwa równoległe scalenia tego samego duplikatu (A←D i B←D)
    blokowały najpierw swoje pary, potem autora, a odbiornik kosza sięgał
    po parę drugiej transakcji → zakleszczenie.
    """
    pks = {a.pk for a in autorzy}
    zywi = (
        manager_z_koszem(Autor)
        .select_for_update()
        .filter(pk__in=pks, deleted_at__isnull=True)
        .order_by("pk")
    )
    return len(list(zywi)) == len(pks)


def oznacz_pary_jako_scalone(glowny_autor, autor_duplikat, user):
    """Oznacz oczekujące pary (główny, duplikat) jako scalone.

    Wszystkie — także para z drugiego trybu skanowania i wołanie bez
    ``candidate_id`` („Scal wszystkie”). Pozostałe pary duplikatu usuwa
    odbiornik kosza (``deduplikator_autorow.receivers``).
    """
    from django.utils import timezone

    from deduplikator_autorow.models import DuplicateCandidate

    return DuplicateCandidate.objects.filter(
        status=DuplicateCandidate.Status.PENDING,
        main_autor=glowny_autor,
        duplicate_autor=autor_duplikat,
    ).update(
        status=DuplicateCandidate.Status.MERGED,
        reviewed_at=timezone.now(),
        reviewed_by=user,
    )


def scal_autora(
    glowny_autor,
    autor_duplikat,
    user,
    skip_pbn=False,
    auto_assign_discipline=False,
    use_subdiscipline=False,
    uczelnia=None,
):
    """
    Scala duplikat autora na głównego autora.

    Args:
        glowny_autor: Obiekt Autor głównego autora
        autor_duplikat: Obiekt Autor duplikatu
        user: Użytkownik zlecający operację
        skip_pbn: Jeśli True, nie dodawaj publikacji do kolejki PBN
        auto_assign_discipline: Jeśli True, przypisz główną dyscyplinę autora
            do prac bez dyscypliny
        use_subdiscipline: Jeśli True, użyj subdyscypliny autora jako
            dyscypliny dla prac bez dyscypliny
        uczelnia: Uczelnia (z requestu), zapisywana na wpisach kolejki PBN —
            w instalacji wielouczelnianej wymagana do wysyłki w tle

    Returns:
        dict: Wynik operacji scalania zawierający szczegóły przemapowań
    """
    from bpp.models import (
        Patent_Autor,
        Praca_Doktorska,
        Praca_Habilitacyjna,
        Wydawnictwo_Ciagle_Autor,
        Wydawnictwo_Zwarte_Autor,
    )

    results = {
        "success": True,
        "warnings": [],
        "updated_records": [],
        "total_updated": 0,
        "publications_queued_for_pbn": [],
        "disciplines_transferred": [],
    }

    # Scalenie autora z nim samym przeniosłoby jego prace „na niego”, a potem
    # skasowało go razem z autorstwami — nic nie robimy.
    if glowny_autor.pk == autor_duplikat.pk:
        results["success"] = False
        results["error"] = BLAD_SCALANIA_Z_SAMYM_SOBA
        return results

    # Modele rekordów autorstwa: (model, etykieta, czy logować transfer publikacji).
    # Tylko Wydawnictwo_Ciagle_Autor loguje PUBLICATION_TRANSFER w LogScalania —
    # zachowane jako historyczny quirk oryginalnego kodu.
    authorship_models = [
        ("Wydawnictwo_Ciagle_Autor", Wydawnictwo_Ciagle_Autor, True),
        ("Wydawnictwo_Zwarte_Autor", Wydawnictwo_Zwarte_Autor, False),
        ("Patent_Autor", Patent_Autor, False),
    ]
    # Proste publikacje (sam obiekt jest publikacją). Trzeci element to opis
    # konfliktu dla modeli z regułą „jeden żywy wiersz na autora"; ``None``
    # znaczy, że autor może mieć takich prac wiele (doktorat).
    simple_models = [
        ("Praca_Habilitacyjna", Praca_Habilitacyjna, "obaj mają pracę habilitacyjną"),
        ("Praca_Doktorska", Praca_Doktorska, None),
    ]

    try:
        with transaction.atomic():
            if not _zablokuj_zywych_autorow(glowny_autor, autor_duplikat):
                # Scalony/usunięty równolegle (druga karta, inna osoba)
                # między odczytem w widoku a tą transakcją. Nie awaria.
                results["success"] = False
                results["error"] = BLAD_DUPLIKAT_JUZ_W_KOSZU
                return results

            # Store duplicate info before deletion
            duplicate_autor_str = str(autor_duplikat)
            duplicate_autor_id = autor_duplikat.pk

            # Get Scientist references if available
            main_scientist = (
                glowny_autor.pbn_uid if hasattr(glowny_autor, "pbn_uid") else None
            )
            duplicate_scientist = (
                autor_duplikat.pbn_uid if hasattr(autor_duplikat, "pbn_uid") else None
            )

            # Wspólny kontekst dla wpisów LogScalania.
            log_ctx = {
                # Pole ma 500 znaków; za długi opis wycofałby całe scalenie.
                "duplicate_autor_str": duplicate_autor_str[:500],
                "duplicate_autor_id": duplicate_autor_id,
                "main_scientist": main_scientist,
                "duplicate_scientist": duplicate_scientist,
            }

            # Historia admina: zmiana na autorze głównym (z wersją — Autor jest
            # wersjonowany), zmiana na każdej przeniesionej pracy i usunięcie
            # duplikatu. Prace zbieramy PRZED przeniesieniem.
            prace = _prace_autora(autor_duplikat, authorship_models, simple_models)
            komentarz = (
                f"Scalono z duplikatem „{duplicate_autor_str}” "
                f"(ID {duplicate_autor_id}) — deduplikator autorów."
            )
            with zmiana_rekordu(user, glowny_autor, komentarz) as zmiana:
                # 0. Transfer disciplines from duplicate to main author
                _transfer_disciplines(
                    glowny_autor, autor_duplikat, user, log_ctx, results
                )

                # 1-3. Rekordy autorstwa (ciągłe, zwarte, patenty)
                for model_label, model, log_publication in authorship_models:
                    for record in wiersze_do_transferu(model, autor_duplikat):
                        _transfer_authorship_record(
                            record,
                            glowny_autor,
                            user,
                            skip_pbn,
                            auto_assign_discipline,
                            use_subdiscipline,
                            model_label,
                            log_publication,
                            log_ctx,
                            results,
                            uczelnia=uczelnia,
                        )

                # 4-5. Prace doktorskie / habilitacyjne
                for model_label, model, opis_konfliktu in simple_models:
                    _transfer_simple_authorship(
                        model,
                        model_label,
                        glowny_autor,
                        autor_duplikat,
                        user,
                        skip_pbn,
                        results,
                        uczelnia=uczelnia,
                        opis_konfliktu=opis_konfliktu,
                    )

                # 6. Osiągnięcia artystyczne (FD 697)
                _transfer_osiagniec_artystycznych(glowny_autor, autor_duplikat, results)

                zmiana.komentarz = (
                    f"{komentarz} Przeniesiono rekordów: {results['total_updated']}."
                )

            for model, pks in prace.items():
                # Prace nie są wersjonowane — wystarczą wpisy po fakcie.
                with zmiany_rekordow(
                    user,
                    model,
                    pks,
                    f"Autor „{duplicate_autor_str}” zastąpiony przez "
                    f"„{glowny_autor}” (scalenie autorów).",
                ):
                    pass
            zarejestruj_usuniecie(
                user,
                autor_duplikat,
                f"Usunięto po scaleniu z autorem „{glowny_autor}” "
                f"(ID {glowny_autor.pk}) — deduplikator autorów.",
            )
            oznacz_pary_jako_scalone(glowny_autor, autor_duplikat, user)
            # Kosz → odbiornik usuwa pozostałe oczekujące pary duplikatu.
            autor_duplikat.delete()

            from deduplikator_autorow.models import LogScalania

            # Wpis zbiorczy przy KAŻDYM scaleniu — także duplikatu bez prac;
            # z niego widok scalania mówi później, z kim autora scalono.
            LogScalania.objects.create(
                main_autor=glowny_autor,
                operation_type="AUTHOR_DELETED",
                operation_details=f"Scalono autora: przeniesiono "
                f"{results['total_updated']} publikacji i "
                f"{len(results['disciplines_transferred'])} dyscyplin",
                created_by=user,
                publications_transferred=results["total_updated"],
                disciplines_transferred=len(results["disciplines_transferred"]),
                warnings="\n".join(results["warnings"]),
                **log_ctx,
            )

            return results

    except KonfliktScalania as e:
        # Sprzeczne dane, nie awaria — operator ma dostać komunikat, którym może
        # coś zrobić, a Rollbar nie ma dostać szumu. `transaction.atomic` już
        # wycofał częściowe zmiany.
        logger.info("Scalanie autorow przerwane konfliktem danych: %s", e)
        results["success"] = False
        results["error"] = str(e)
        return results

    except Exception as e:
        traceback.print_exc()
        capture_exception(sys.exc_info())
        results["success"] = False
        results["error"] = str(e)
        return results


def scal_autorow(
    main_scientist_id: str,
    duplicate_scientist_id: str,
    user,
    skip_pbn: bool = False,
    auto_assign_discipline: bool = False,
    use_subdiscipline: bool = False,
    uczelnia=None,
) -> dict:
    """
    Scala automatycznie duplikaty autorów.

    Args:
        main_scientist_id: ID głównego autora (Scientist)
        duplicate_scientist_id: ID duplikatu autora (Scientist)
        user: Użytkownik zlecający operację
        skip_pbn: Jeśli True, nie dodawaj publikacji do kolejki PBN
        auto_assign_discipline: Jeśli True, przypisz główną dyscyplinę autora
            do prac bez dyscypliny
        use_subdiscipline: Jeśli True, użyj subdyscypliny autora jako
            dyscypliny dla prac bez dyscypliny
        uczelnia: Uczelnia zapisywana na wpisach kolejki PBN (multi-hosted)

    Returns:
        dict: Wynik operacji scalania

    Raises:
        ValueError: Gdy autorzy nie są na liście duplikatów lub nie istnieją
    """
    try:
        # Pobierz głównego Scientist
        glowny_autor = Autor.objects.get(pk=main_scientist_id)
        autor_duplikat = Autor.objects.get(pk=duplicate_scientist_id)

        if not glowny_autor or not autor_duplikat:
            return {
                "success": False,
                "error": "Jeden z autorów nie ma odpowiednika w BPP",
            }

        # Sprawdź czy duplikat jest na liście duplikatów głównego autora
        if not glowny_autor.pbn_uid.osobazinstytucji:
            return {
                "success": False,
                "error": "Główny autor nie ma związanej osoby z instytucji",
            }

        analiza_result = analiza_duplikatow(glowny_autor.pbn_uid.osobazinstytucji)

        if "error" in analiza_result:
            return {
                "success": False,
                "error": f"Błąd analizy duplikatów: {analiza_result['error']}",
            }

        # Sprawdź czy autor_duplikat jest w liście duplikatów
        duplikaty_ids = [d["autor"].pk for d in analiza_result["analiza"]]
        if autor_duplikat.pk not in duplikaty_ids:
            return {
                "success": False,
                "error": "Autor duplikat nie znajduje się na liście duplikatów "
                "głównego autora",
            }

        # Store duplicate info before deletion
        duplicate_autor_str = str(autor_duplikat)

        # Wykonaj scalanie
        result = scal_autora(
            glowny_autor,
            autor_duplikat,
            user,
            skip_pbn=skip_pbn,
            auto_assign_discipline=auto_assign_discipline,
            use_subdiscipline=use_subdiscipline,
            uczelnia=uczelnia,
        )

        # Dodaj informacje o autorach do wyniku
        result["main_author"] = str(glowny_autor)
        result["duplicate_author"] = duplicate_autor_str

        return result

    except Autor.DoesNotExist as e:
        return {"success": False, "error": f"Nie znaleziono autora o ID: {str(e)}"}
    except Exception as e:
        zaloguj_polkniety_wyjatek(
            "Scalanie duplikatu autora — nieoczekiwany błąd operacji scalania",
            logger=logger,
            do_monitoringu=True,
        )
        return {"success": False, "error": f"Nieoczekiwany błąd: {str(e)}"}
