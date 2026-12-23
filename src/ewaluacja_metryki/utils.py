import logging
from decimal import Decimal

from django.db import transaction
from django.db.models import Q, Sum

from bpp.models import Autor_Dyscyplina
from bpp.util import zaloguj_polkniety_wyjatek

from .models import MetrykaAutora

logger = logging.getLogger(__name__)


def get_default_rodzaje_autora():
    """
    Pobiera domyślną listę rodzajów autorów dla generowania metryk.

    Zwraca listę skrótów rodzajów autorów, którzy mają ustawioną flagę licz_sloty=True.
    Ta funkcja zapewnia spójność parametrów między różnymi przepływami generowania metryk
    (formularz w ewaluacja_metryki oraz funkcja 'optymalizuj przed').

    Returns:
        list: Lista skrótów rodzajów autorów (np. ['N', 'D', 'B'])
    """
    from ewaluacja_common.models import Rodzaj_Autora

    return list(
        Rodzaj_Autora.objects.filter(licz_sloty=True).values_list("skrot", flat=True)
    )


def rozstrzygnij_okres(okres=None, rok_min=None, rok_max=None):
    """Ustal okres ewaluacji i lata, dla których liczymy metryki.

    - ``okres`` (obiekt ``OkresEwaluacji`` albo jego pk) — lata brane z okresu,
      o ile nie podano ich jawnie;
    - bez ``okres``, ale z ``rok_min`` — okres zawierający podane lata
      (``ValueError``, gdy żaden ich nie obejmuje);
    - bez niczego — okres domyślny (zawierający bieżący rok).

    Zwraca krotkę ``(okres, rok_min, rok_max)``.
    """
    from ewaluacja_common.models import OkresEwaluacji
    from ewaluacja_common.okres import okres_domyslny

    if okres is not None and not isinstance(okres, OkresEwaluacji):
        okres = OkresEwaluacji.objects.get(pk=okres)

    if okres is None:
        if rok_min is not None or rok_max is not None:
            od = rok_min if rok_min is not None else rok_max
            do = rok_max if rok_max is not None else rok_min
            okres = OkresEwaluacji.objects.filter(
                rok_od__lte=od, rok_do__gte=do
            ).first()
            if okres is None:
                raise ValueError(f"Brak okresu ewaluacji obejmującego lata {od}–{do}")
        else:
            okres = okres_domyslny()
            if okres is None:
                raise ValueError("Brak zdefiniowanych okresów ewaluacji")

    if rok_min is None:
        rok_min = okres.rok_od
    if rok_max is None:
        rok_max = okres.rok_do
    return okres, rok_min, rok_max


def jednostka_metryki(autor, uczelnia=None):
    """Aktualna jednostka autora, a dla osoby, która odeszła — ostatnia
    prawdziwa jednostka, w której pracowała (w ``uczelnia``, gdy podana)."""
    jednostka = autor.aktualna_jednostka
    if jednostka is not None and jednostka.skupia_pracownikow:
        return jednostka
    zakonczone = autor.autor_jednostka_set.filter(
        jednostka__skupia_pracownikow=True, zakonczyl_prace__isnull=False
    )
    if uczelnia is not None:
        zakonczone = zakonczone.filter(jednostka__uczelnia=uczelnia)
    ostatnie = (
        zakonczone.select_related("jednostka__uczelnia")
        .order_by("-zakonczyl_prace", "-pk")
        .first()
    )
    return ostatnie.jednostka if ostatnie is not None else jednostka


def oblicz_metryki_dla_autora(
    autor,
    dyscyplina,
    uczelnia,
    rok_min=None,
    rok_max=None,
    minimalny_pk=Decimal("0.01"),
    slot_maksymalny=None,
    okres=None,
):
    """
    Oblicza metryki ewaluacyjne dla pojedynczego autora i dyscypliny.

    Args:
        autor: Obiekt Autor
        dyscyplina: Obiekt Dyscyplina_Naukowa
        uczelnia: Obiekt Uczelnia (wymagany - metryki są per uczelnia)
        rok_min: Początkowy rok okresu ewaluacji (domyślnie początek okresu)
        rok_max: Końcowy rok okresu ewaluacji (domyślnie koniec okresu)
        minimalny_pk: Minimalny próg punktów
        okres: OkresEwaluacji (domyślnie wg lat albo okres domyślny)
        slot_maksymalny: Maksymalny slot dla autora (jeśli None, pobierany z IloscUdzialowDlaAutoraZaCalosc)

    Returns:
        Tuple (metryka, created) - obiekt MetrykaAutora i bool czy został utworzony
    """
    okres, rok_min, rok_max = rozstrzygnij_okres(okres, rok_min, rok_max)

    # Jeśli nie podano slot_maksymalny, pobierz z IloscUdzialowDlaAutoraZaCalosc
    if slot_maksymalny is None:
        from ewaluacja_liczba_n.models import IloscUdzialowDlaAutoraZaCalosc

        # Agreguj slot limits dla danej uczelni (fix: nie sumuj wszystkich uczelni)
        aggregated = IloscUdzialowDlaAutoraZaCalosc.objects.filter(
            autor=autor, dyscyplina_naukowa=dyscyplina, uczelnia=uczelnia, okres=okres
        ).aggregate(total_slots=Sum("ilosc_udzialow"))

        if aggregated["total_slots"] is not None:
            slot_maksymalny = aggregated["total_slots"]
        else:
            # Brak wpisu oznacza brak wymiaru etatu - nie można obliczyć metryki
            # Propagujemy wyjątek dalej aby wywołująca funkcja mogła go obsłużyć
            raise IloscUdzialowDlaAutoraZaCalosc.DoesNotExist(
                f"No IloscUdzialowDlaAutoraZaCalosc found for autor={autor.id}, dyscyplina={dyscyplina.id}"
            )

    # Pobierz główną jednostkę autora
    jednostka = jednostka_metryki(autor, uczelnia)

    # Pobierz rodzaj autora dla najnowszego roku
    from bpp.models import Autor_Dyscyplina

    autor_dyscyplina = (
        Autor_Dyscyplina.objects.filter(
            Q(autor=autor)
            & (Q(dyscyplina_naukowa=dyscyplina) | Q(subdyscyplina_naukowa=dyscyplina))
        )
        .order_by("-rok")
        .first()
    )

    rodzaj_autora_skrot = " "
    if autor_dyscyplina and autor_dyscyplina.rodzaj_autora:
        rodzaj_autora_skrot = autor_dyscyplina.rodzaj_autora.skrot

    uczelnia_id = uczelnia.pk if uczelnia is not None else None

    # Oblicz metryki algorytmem plecakowym
    (
        punkty_nazbierane,
        prace_nazbierane_ids,
        slot_nazbierany,
    ) = autor.zbieraj_sloty(
        zadany_slot=slot_maksymalny,
        rok_min=rok_min,
        rok_max=rok_max,
        minimalny_pk=minimalny_pk,
        dyscyplina_id=dyscyplina.pk,
        uczelnia_id=uczelnia_id,
    )

    # Convert cache PKs to stable rekord_ids (survives cache rebuilds from pin/unpin)
    from bpp.models.cache import Cache_Punktacja_Autora_Query

    if prace_nazbierane_ids:
        # read-side multi-uczelnia: zawężone transitive po autor_id+dyscyplina_id;
        # rewizja per-uczelnia metryk należy do federacji, nie R1.
        prace_nazbierane_rekord_ids = list(
            Cache_Punktacja_Autora_Query.objects.filter(
                pk__in=prace_nazbierane_ids
            ).values_list("rekord_id", flat=True)
        )
    else:
        prace_nazbierane_rekord_ids = []

    # Oblicz metryki dla wszystkich prac
    (
        punkty_wszystkie,
        prace_wszystkie_ids,
        slot_wszystkie,
    ) = autor.zbieraj_sloty(
        zadany_slot=slot_maksymalny,
        rok_min=rok_min,
        rok_max=rok_max,
        minimalny_pk=minimalny_pk,
        dyscyplina_id=dyscyplina.pk,
        akcja="wszystko",
        uczelnia_id=uczelnia_id,
    )

    # Convert cache PKs to stable rekord_ids
    if prace_wszystkie_ids:
        # read-side multi-uczelnia: zawężone transitive po autor_id+dyscyplina_id;
        # rewizja per-uczelnia metryk należy do federacji, nie R1.
        prace_wszystkie_rekord_ids = list(
            Cache_Punktacja_Autora_Query.objects.filter(
                pk__in=prace_wszystkie_ids
            ).values_list("rekord_id", flat=True)
        )
    else:
        prace_wszystkie_rekord_ids = []

    # Calculate derived fields manually to ensure correct values
    slot_nazbierany_decimal = Decimal(str(slot_nazbierany))
    slot_wszystkie_decimal = Decimal(str(slot_wszystkie))
    punkty_nazbierane_decimal = Decimal(str(punkty_nazbierane))
    punkty_wszystkie_decimal = Decimal(str(punkty_wszystkie))

    # Calculate averages
    if slot_nazbierany_decimal and slot_nazbierany_decimal > 0:
        srednia_za_slot_nazbierana = punkty_nazbierane_decimal / slot_nazbierany_decimal
    else:
        srednia_za_slot_nazbierana = Decimal("0")

    if slot_wszystkie_decimal and slot_wszystkie_decimal > 0:
        srednia_za_slot_wszystkie = punkty_wszystkie_decimal / slot_wszystkie_decimal
    else:
        srednia_za_slot_wszystkie = Decimal("0")

    # Calculate slot utilization percentage
    if slot_maksymalny and slot_maksymalny > 0:
        procent_wykorzystania_slotow = (slot_nazbierany_decimal / slot_maksymalny) * 100
    else:
        procent_wykorzystania_slotow = Decimal("0")

    # Delete existing metric and create fresh one to properly update JSONField values
    # update_or_create() doesn't reliably detect changes in JSONField (prace_nazbierane)
    with transaction.atomic():
        MetrykaAutora.objects.filter(
            autor=autor, dyscyplina_naukowa=dyscyplina, uczelnia=uczelnia, okres=okres
        ).delete()

        metryka = MetrykaAutora.objects.create(
            autor=autor,
            dyscyplina_naukowa=dyscyplina,
            uczelnia=uczelnia,
            okres=okres,
            jednostka=jednostka,
            slot_maksymalny=slot_maksymalny,
            slot_nazbierany=slot_nazbierany_decimal,
            punkty_nazbierane=punkty_nazbierane_decimal,
            prace_nazbierane=prace_nazbierane_rekord_ids,
            slot_wszystkie=slot_wszystkie_decimal,
            punkty_wszystkie=punkty_wszystkie_decimal,
            prace_wszystkie=prace_wszystkie_rekord_ids,
            liczba_prac_wszystkie=len(prace_wszystkie_rekord_ids),
            rok_min=rok_min,
            rok_max=rok_max,
            rodzaj_autora=rodzaj_autora_skrot,
            srednia_za_slot_nazbierana=srednia_za_slot_nazbierana,
            srednia_za_slot_wszystkie=srednia_za_slot_wszystkie,
            procent_wykorzystania_slotow=procent_wykorzystania_slotow,
        )
        created = True  # Always created since we deleted first

    return metryka, created


def _okres_dla_publikacji(publikacja, okres, rok_min, rok_max):
    """Jak ``rozstrzygnij_okres``, ale bez żadnych wskazówek bierze okres,
    do którego należy rok publikacji (zamiast okresu domyślnego)."""
    if okres is None and rok_min is None and rok_max is None:
        from ewaluacja_common.okres import okres_domyslny

        okres = okres_domyslny(rok=getattr(publikacja, "rok", None))
    return rozstrzygnij_okres(okres, rok_min, rok_max)


def przelicz_metryki_dla_publikacji(publikacja, rok_min=None, rok_max=None, okres=None):
    """
    Przelicza metryki dla wszystkich autorów danej publikacji z przypisanymi dyscyplinami.

    UWAGA: Przelicza metryki dla WSZYSTKICH autorów, niezależnie od tego czy ich dyscyplina
    jest przypięta czy nie. Jest to konieczne, ponieważ zmiana statusu przypięcia jednego
    autora wpływa na dystrybucję slotów i punktów dla wszystkich pozostałych autorów.

    Args:
        publikacja: Obiekt publikacji (Wydawnictwo_Ciagle, Wydawnictwo_Zwarte)
        rok_min: Początkowy rok okresu ewaluacji (domyślnie początek okresu)
        rok_max: Końcowy rok okresu ewaluacji (domyślnie koniec okresu)
        okres: OkresEwaluacji; domyślnie okres, do którego należy rok
            publikacji (a gdy publikacja nie ma roku — okres domyślny)

    Returns:
        Lista tuple (autor, dyscyplina, metryka) dla przeliczonych metryk
    """
    okres, rok_min, rok_max = _okres_dla_publikacji(publikacja, okres, rok_min, rok_max)

    results = []

    # Zbierz wszystkich unikalnych AUTORÓW z tej publikacji (bez dyscyplin na razie)
    autorzy = set()
    for autor_assignment in publikacja.autorzy_set.all():
        if autor_assignment.dyscyplina_naukowa is not None:
            autorzy.add(autor_assignment.autor)

    # Dla każdego autora znajdź WSZYSTKIE jego dyscypliny za okres rok_min - rok_max
    autorzy_do_przeliczenia = set()
    for autor in autorzy:
        # Znajdź wszystkie wpisy Autor_Dyscyplina dla tego autora za okres ewaluacji
        autor_dyscypliny = Autor_Dyscyplina.objects.filter(
            autor=autor, rok__gte=rok_min, rok__lte=rok_max
        )

        for ad in autor_dyscypliny:
            # Dodaj główną dyscyplinę
            if ad.dyscyplina_naukowa is not None:
                autorzy_do_przeliczenia.add((autor, ad.dyscyplina_naukowa))
            # Dodaj subdyscyplinę jeśli jest
            if ad.subdyscyplina_naukowa is not None:
                autorzy_do_przeliczenia.add((autor, ad.subdyscyplina_naukowa))

    # Przelicz metryki dla wszystkich par (autor, dyscyplina)
    for autor, dyscyplina in autorzy_do_przeliczenia:
        jednostka = jednostka_metryki(autor)
        if jednostka is None or not jednostka.skupia_pracownikow:
            continue  # reguła R2: brak home-uczelni → brak metryki
        uczelnia = jednostka.uczelnia
        try:
            metryka, _ = oblicz_metryki_dla_autora(
                autor=autor,
                dyscyplina=dyscyplina,
                uczelnia=uczelnia,
                rok_min=rok_min,
                rok_max=rok_max,
                okres=okres,
            )
            results.append((autor, dyscyplina, metryka))
        except Exception as e:
            # oblicz_metryki_dla_autora() sama sprawdza warunki
            logger.info(
                f"Pominięto przeliczanie metryki dla {autor} - {dyscyplina.nazwa}: {e}"
            )
            continue

    return results


def _prepare_rodzaje_autora(rodzaje_autora):
    """Przygotowuje listę rodzajów autorów do przetworzenia."""
    if rodzaje_autora is None:
        rodzaje_autora = ["N", "D", "B", "Z", " "]

    # Obsługa "brak danych" - dodaj możliwe reprezentacje
    if " " in rodzaje_autora:
        rodzaje_autora = list(rodzaje_autora)  # Skopiuj listę
        rodzaje_autora.append(None)
        rodzaje_autora.append("")

    return rodzaje_autora


def _get_ilosc_udzialow_queryset(ilosc_udzialow_queryset, uczelnia=None, okres=None):
    """Pobiera queryset IloscUdzialowDlaAutoraZaCalosc — zawsze zawężony do
    okresu ``okres`` (gdy podany), także gdy wywołujący podał własny queryset:
    udziały z innego okresu dałyby metryce błędny ``slot_maksymalny``."""
    from ewaluacja_liczba_n.models import IloscUdzialowDlaAutoraZaCalosc

    if ilosc_udzialow_queryset is not None:
        qs = ilosc_udzialow_queryset
    else:
        qs = IloscUdzialowDlaAutoraZaCalosc.objects.filter(
            autor__deleted_at__isnull=True
        )
        if uczelnia is not None:
            qs = qs.filter(uczelnia=uczelnia)
    if okres is not None:
        qs = qs.filter(okres=okres)
    return qs


def _should_skip_author(autor, dyscyplina, rodzaje_autora, rok_min, rok_max):
    """
    Sprawdza czy autor powinien być pominięty na podstawie rodzaju_autora.

    Sprawdza czy autor miał JAKIKOLWIEK odpowiedni rodzaj_autora w okresie
    ewaluacji (rok_min do rok_max), nie tylko w najnowszym roku.

    Args:
        autor: Obiekt Autor
        dyscyplina: Obiekt Dyscyplina_Naukowa
        rodzaje_autora: Lista akceptowalnych skrótów rodzajów autorów
        rok_min: Początkowy rok okresu ewaluacji
        rok_max: Końcowy rok okresu ewaluacji

    Returns:
        Tuple (bool, Autor_Dyscyplina): (czy_pominąć, najnowszy_rekord_w_okresie)
    """
    # Pobierz wszystkie rekordy w okresie ewaluacji
    autor_dyscyplina_w_okresie = Autor_Dyscyplina.objects.filter(
        Q(autor=autor)
        & (Q(dyscyplina_naukowa=dyscyplina) | Q(subdyscyplina_naukowa=dyscyplina))
        & Q(rok__gte=rok_min)
        & Q(rok__lte=rok_max)
    ).order_by("-rok")

    if not autor_dyscyplina_w_okresie.exists():
        # Brak jakichkolwiek rekordów w okresie ewaluacji
        return True, None

    # Sprawdź czy JAKIKOLWIEK rekord w okresie ma odpowiedni rodzaj_autora
    for ad in autor_dyscyplina_w_okresie:
        if ad.rodzaj_autora and ad.rodzaj_autora.skrot in rodzaje_autora:
            # Znaleziono rekord z odpowiednim rodzajem - NIE pomijaj autora
            # Zwróć najnowszy rekord jako referencję
            return False, autor_dyscyplina_w_okresie.first()

    # Żaden rekord w okresie nie ma odpowiedniego rodzaju_autora
    return True, autor_dyscyplina_w_okresie.first()


def _calculate_metrics_data(
    autor, dyscyplina, uczelnia, slot_maksymalny, rok_min, rok_max, minimalny_pk
):
    """Oblicza dane metryk dla autora."""
    from bpp.models.cache import Cache_Punktacja_Autora_Query

    uczelnia_id = uczelnia.pk if uczelnia is not None else None

    # Oblicz metryki algorytmem plecakowym
    (
        punkty_nazbierane,
        prace_nazbierane_ids,
        slot_nazbierany,
    ) = autor.zbieraj_sloty(
        zadany_slot=slot_maksymalny,
        rok_min=rok_min,
        rok_max=rok_max,
        minimalny_pk=minimalny_pk,
        dyscyplina_id=dyscyplina.pk,
        uczelnia_id=uczelnia_id,
    )

    # Convert cache PKs to stable rekord_ids
    if prace_nazbierane_ids:
        # read-side multi-uczelnia: zawężone transitive po autor_id+dyscyplina_id;
        # rewizja per-uczelnia metryk należy do federacji, nie R1.
        prace_nazbierane_rekord_ids = list(
            Cache_Punktacja_Autora_Query.objects.filter(
                pk__in=prace_nazbierane_ids
            ).values_list("rekord_id", flat=True)
        )
    else:
        prace_nazbierane_rekord_ids = []

    # Oblicz metryki dla wszystkich prac
    (
        punkty_wszystkie,
        prace_wszystkie_ids,
        slot_wszystkie,
    ) = autor.zbieraj_sloty(
        zadany_slot=slot_maksymalny,
        rok_min=rok_min,
        rok_max=rok_max,
        minimalny_pk=minimalny_pk,
        dyscyplina_id=dyscyplina.pk,
        akcja="wszystko",
        uczelnia_id=uczelnia_id,
    )

    # Convert cache PKs to stable rekord_ids
    if prace_wszystkie_ids:
        # read-side multi-uczelnia: zawężone transitive po autor_id+dyscyplina_id;
        # rewizja per-uczelnia metryk należy do federacji, nie R1.
        prace_wszystkie_rekord_ids = list(
            Cache_Punktacja_Autora_Query.objects.filter(
                pk__in=prace_wszystkie_ids
            ).values_list("rekord_id", flat=True)
        )
    else:
        prace_wszystkie_rekord_ids = []

    return {
        "punkty_nazbierane": punkty_nazbierane,
        "prace_nazbierane_ids": prace_nazbierane_rekord_ids,
        "slot_nazbierany": slot_nazbierany,
        "punkty_wszystkie": punkty_wszystkie,
        "prace_wszystkie_ids": prace_wszystkie_rekord_ids,
        "slot_wszystkie": slot_wszystkie,
    }


def _create_or_update_metryka(
    autor,
    dyscyplina,
    uczelnia,
    jednostka,
    slot_maksymalny,
    metrics_data,
    rok_min,
    rok_max,
    rodzaj_autora_skrot,
    okres,
):
    """Tworzy lub aktualizuje metrykę autora (w danym okresie ewaluacji)."""
    return MetrykaAutora.objects.update_or_create(
        autor=autor,
        dyscyplina_naukowa=dyscyplina,
        uczelnia=uczelnia,
        okres=okres,
        defaults={
            "jednostka": jednostka,
            "slot_maksymalny": slot_maksymalny,
            "slot_nazbierany": Decimal(str(metrics_data["slot_nazbierany"])),
            "punkty_nazbierane": Decimal(str(metrics_data["punkty_nazbierane"])),
            "prace_nazbierane": metrics_data["prace_nazbierane_ids"],
            "slot_wszystkie": Decimal(str(metrics_data["slot_wszystkie"])),
            "punkty_wszystkie": Decimal(str(metrics_data["punkty_wszystkie"])),
            "prace_wszystkie": metrics_data["prace_wszystkie_ids"],
            "liczba_prac_wszystkie": len(metrics_data["prace_wszystkie_ids"]),
            "rok_min": rok_min,
            "rok_max": rok_max,
            "rodzaj_autora": rodzaj_autora_skrot,
        },
    )


def _process_single_author(
    ilosc_udzialow,
    idx,
    total,
    processed,
    rodzaje_autora,
    rok_min,
    rok_max,
    minimalny_pk,
    progress_callback,
    logger_output,
    okres=None,
):
    """Przetwarza pojedynczego autora i zwraca wynik."""
    okres, rok_min, rok_max = rozstrzygnij_okres(okres, rok_min, rok_max)
    autor = ilosc_udzialow.autor
    dyscyplina = ilosc_udzialow.dyscyplina_naukowa
    uczelnia = ilosc_udzialow.uczelnia
    slot_maksymalny = ilosc_udzialow.ilosc_udzialow

    # Wywołaj progress callback jeśli jest dostępny
    if progress_callback:
        try:
            progress_callback(
                current=idx,
                total=total,
                autor=autor,
                dyscyplina=dyscyplina,
                processed=processed,
            )
        except Exception:
            # Ignore errors in progress reporting
            zaloguj_polkniety_wyjatek(
                "Wywołanie progress_callback przy obliczaniu metryk autora "
                f"(idx={idx}/{total}) nie powiodło się",
                logger=logger,
                do_monitoringu=True,
            )

    try:
        with transaction.atomic():
            # Sprawdź czy autor powinien być pominięty
            should_skip, autor_dyscyplina = _should_skip_author(
                autor, dyscyplina, rodzaje_autora, rok_min, rok_max
            )

            if should_skip:
                rodzaj_skrot = (
                    autor_dyscyplina.rodzaj_autora.skrot
                    if autor_dyscyplina and autor_dyscyplina.rodzaj_autora
                    else "None"
                )
                msg = (
                    f"Pominięto {autor} - {dyscyplina.nazwa}: rodzaj_autora = "
                    f"'{rodzaj_skrot}'"
                )
                logger.info(msg)
                if logger_output:
                    logger_output.write(msg)
                return "skipped", msg

            # Pobierz główną jednostkę autora
            jednostka = jednostka_metryki(autor, uczelnia)

            # Oblicz dane metryk
            metrics_data = _calculate_metrics_data(
                autor,
                dyscyplina,
                uczelnia,
                slot_maksymalny,
                rok_min,
                rok_max,
                minimalny_pk,
            )

            # Pobierz rodzaj autora
            rodzaj_autora_skrot = " "
            if autor_dyscyplina and autor_dyscyplina.rodzaj_autora:
                rodzaj_autora_skrot = autor_dyscyplina.rodzaj_autora.skrot

            # Utwórz lub zaktualizuj metrykę
            metryka, created = _create_or_update_metryka(
                autor,
                dyscyplina,
                uczelnia,
                jednostka,
                slot_maksymalny,
                metrics_data,
                rok_min,
                rok_max,
                rodzaj_autora_skrot,
                okres,
            )

            action = "utworzono" if created else "zaktualizowano"
            msg = (
                f"[{processed + 1}/{total}] {action} metrykę dla {autor} - {dyscyplina.nazwa}: "
                f"nazbierane {metrics_data['punkty_nazbierane']:.2f} pkt / {metrics_data['slot_nazbierany']:.2f} slotów, "
                f"średnia {metryka.srednia_za_slot_nazbierana:.2f} pkt/slot"
            )
            logger.debug(msg)
            return "processed", msg

    except Exception as e:
        msg = f"Błąd przy przetwarzaniu {autor} - {dyscyplina.nazwa}: {str(e)}"
        logger.error(msg)
        if logger_output:
            logger_output.write(msg)
        return "error", msg


def generuj_metryki(
    rok_min=None,
    rok_max=None,
    minimalny_pk=Decimal("0.01"),
    nadpisz=True,
    rodzaje_autora=None,
    progress_callback=None,
    logger_output=None,
    ilosc_udzialow_queryset=None,
    uczelnia=None,
    okres=None,
):
    """
    Generuje metryki ewaluacyjne dla autorów.

    Wspólna funkcja używana przez zadanie Celery i komendę zarządzającą.

    Args:
        rok_min: Początkowy rok okresu ewaluacji
        rok_max: Końcowy rok okresu ewaluacji
        minimalny_pk: Minimalny próg punktów
        nadpisz: Czy nadpisywać istniejące metryki
        rodzaje_autora: Lista rodzajów autorów do przetworzenia (domyślnie wszystkie)
        progress_callback: Funkcja callback do raportowania postępu (opcjonalne)
        logger_output: Obiekt do logowania wiadomości (opcjonalne, np. self.stdout z komendy)
        ilosc_udzialow_queryset: Opcjonalny queryset IloscUdzialowDlaAutoraZaCalosc (domyślnie wszystkie)
        uczelnia: Uczelnia (zawęża źródłowy queryset i kasowanie przy nadpisz)
        okres: OkresEwaluacji (domyślnie wg lat albo okres domyślny); przy
            ``nadpisz`` kasowane są tylko metryki tego okresu

    Returns:
        Dict z kluczami:
            - processed: liczba przetworzonych autorów
            - skipped: liczba pominiętych autorów
            - errors: liczba błędów
            - total: całkowita liczba autorów do przetworzenia
    """
    okres, rok_min, rok_max = rozstrzygnij_okres(okres, rok_min, rok_max)
    rodzaje_autora = _prepare_rodzaje_autora(rodzaje_autora)
    ilosc_udzialow_qs = _get_ilosc_udzialow_queryset(
        ilosc_udzialow_queryset, uczelnia, okres
    )

    total = ilosc_udzialow_qs.count()

    logger.info(f"Znaleziono {total} autorów do przetworzenia")
    if logger_output:
        logger_output.write(f"Znaleziono {total} autorów do przetworzenia")

    if nadpisz:
        qs = MetrykaAutora.objects.filter(okres=okres)
        if uczelnia is not None:
            qs = qs.filter(uczelnia=uczelnia)
        qs.delete()

    processed = 0
    skipped = 0
    errors = 0

    # Przetwarzaj autorów po kolei z aktualizacją statusu
    for idx, ilosc_udzialow in enumerate(
        ilosc_udzialow_qs.select_related("autor", "dyscyplina_naukowa", "uczelnia"), 1
    ):
        result, msg = _process_single_author(
            ilosc_udzialow,
            idx,
            total,
            processed,
            rodzaje_autora,
            rok_min,
            rok_max,
            minimalny_pk,
            progress_callback,
            logger_output,
            okres=okres,
        )

        if result == "processed":
            processed += 1
        elif result == "skipped":
            skipped += 1
        elif result == "error":
            errors += 1

    return {
        "processed": processed,
        "skipped": skipped,
        "errors": errors,
        "total": total,
    }
