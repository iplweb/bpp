from datetime import date
from decimal import Decimal

from django.db import transaction
from django.db.models import Exists, OuterRef, Q, Subquery
from django.db.models.functions import ExtractYear
from django.utils import timezone

from .models import (
    IloscUdzialowDlaAutoraZaCalosc,
    IloscUdzialowDlaAutoraZaRok,
    LiczbaNDlaUczelni,
    domyslny_okres,
    okres_dla_lat,
)


def ustal_okres(okres=None, rok_min=None, rok_max=None):
    """Zwraca krotkę ``(okres, rok_min, rok_max)``.

    - podany ``okres`` → lata z okresu (o ile nie podano ich jawnie),
    - podane tylko lata → okres zawierający ``rok_min`` (tworzony, gdy go
      nie ma); lata zostają takie, jak podano (np. jeden rok w testach),
    - nic nie podano → okres domyślny (zawierający bieżący rok).
    """
    if okres is None:
        okres = domyslny_okres() if rok_min is None else okres_dla_lat(rok_min, rok_max)
    if rok_min is None:
        rok_min = okres.rok_od
    if rok_max is None:
        rok_max = okres.rok_do
    return okres, rok_min, rok_max


def wpisy_dyscyplin_pracownikow(uczelnia, rok_min, rok_max):
    """``Autor_Dyscyplina`` z podanych lat, które liczą się w ``uczelnia``.

    Obecny pracownik (aktualna jednostka w uczelni) — wszystkie lata. Osoba,
    która odeszła i nigdzie teraz nie pracuje — tylko lata, w których trwało
    jej zatrudnienie; gdy w danym roku miała kilka zakończonych zatrudnień,
    decyduje ostatnie. Bez tego zakończenie zatrudnienia zabierałoby ją
    z liczby N także za lata, w których pracowała."""
    from bpp.models import Autor_Dyscyplina, Autor_Jednostka

    ostatnia_uczelnia = (
        Autor_Jednostka.objects.filter(
            autor=OuterRef("autor_id"),
            jednostka__skupia_pracownikow=True,
            zakonczyl_prace__isnull=False,
        )
        .annotate(
            rok_od=ExtractYear("rozpoczal_prace"),
            rok_do=ExtractYear("zakonczyl_prace"),
        )
        .filter(
            Q(rok_od__isnull=True) | Q(rok_od__lte=OuterRef("rok")),
            rok_do__gte=OuterRef("rok"),
        )
        .order_by("-zakonczyl_prace", "-pk")
        .values("jednostka__uczelnia")[:1]
    )
    return (
        Autor_Dyscyplina.objects.filter(rok__gte=rok_min, rok__lte=rok_max)
        .alias(ostatnia_uczelnia=Subquery(ostatnia_uczelnia))
        .filter(
            Q(
                autor__aktualna_jednostka__uczelnia=uczelnia,
                autor__aktualna_jednostka__skupia_pracownikow=True,
            )
            | (
                (
                    Q(autor__aktualna_jednostka__isnull=True)
                    | Q(autor__aktualna_jednostka__skupia_pracownikow=False)
                )
                & Q(ostatnia_uczelnia=uczelnia.pk)
            )
        )
    )


def udzialy_na_koniec_roku(uczelnia, rok):
    """Udziały za ``rok`` bez osób, które odeszły przed jego końcem.

    Rok odejścia liczy się do średniej, ale liczba N na koniec roku i próg 12
    dotyczą stanu na 31 grudnia (w roku bieżącym: na dziś)."""
    from bpp.models import Autor_Jednostka

    dzien = min(date(rok, 12, 31), timezone.localdate())
    zakonczone = Autor_Jednostka.objects.filter(
        autor=OuterRef("autor_id"),
        jednostka__uczelnia=uczelnia,
        jednostka__skupia_pracownikow=True,
    )
    odszedl = (
        Q(autor__aktualna_jednostka__isnull=True)
        | Q(autor__aktualna_jednostka__skupia_pracownikow=False)
    ) & Q(Exists(zakonczone.filter(zakonczyl_prace__lt=dzien)))
    return IloscUdzialowDlaAutoraZaRok.objects.filter(
        uczelnia=uczelnia, rok=rok
    ).filter(~odszedl | Q(Exists(zakonczone.filter(zakonczyl_prace__gte=dzien))))


@transaction.atomic
def oblicz_srednia_liczbe_n_dla_dyscyplin(
    uczelnia, rok_min=None, rok_max=None, okres=None
):
    """
    Oblicza średnią liczbę N dla każdej dyscypliny w przeliczeniu na pełny wymiar czasu pracy.

    Procedura:
    1. Pobiera wszystkie udziały dla autorów z tabeli IloscUdzialowDlaAutoraZaRok
    2. Łączy z danymi o wymiarze etatu z tabeli Autor_Dyscyplina
    3. Oblicza średnią arytmetyczną w przeliczeniu na pełny etat (FTE)
    4. Zapisuje wyniki do tabeli LiczbaNDlaUczelni (dla danego okresu)

    Sankcje wpisane ręcznie dla okresu są zachowywane; wiersze innych
    okresów nie są ruszane.
    """
    from collections import defaultdict

    okres, rok_min, rok_max = ustal_okres(okres, rok_min, rok_max)

    # Okres trwający: średnia tylko z lat, które minęły albo trwają (dziś,
    # w 2026 r., za 2026–2030 liczy się sam 2026 r. → autor wnosi maks. 1).
    rok_max = min(rok_max, okres.ostatni_rok_liczenia())

    rok_kw = dict(rok__gte=rok_min, rok__lte=rok_max)

    # Słownik do przechowywania sum udziałów i wymiarów etatu dla każdej dyscypliny
    dyscyplina_stats = defaultdict(
        lambda: {
            "suma_udzialow": Decimal("0"),
        }
    )

    # Pobierz wszystkie udziały dla autorów w okresie ewaluacji dla tej uczelni
    udzialy = IloscUdzialowDlaAutoraZaRok.objects.filter(
        uczelnia=uczelnia, **rok_kw
    ).select_related("autor", "dyscyplina_naukowa")

    # Dla każdego udziału znajdź odpowiedni rodzaj autora
    from bpp.models.dyscyplina_naukowa import Autor_Dyscyplina

    for udzial in udzialy:
        try:
            # Pobierz rodzaj autora dla autora w danym roku
            autor_dyscyplina = Autor_Dyscyplina.objects.get(
                autor=udzial.autor, rok=udzial.rok
            )

            # Tylko dla pracowników zaliczanych do liczby N
            if (
                autor_dyscyplina.rodzaj_autora
                and autor_dyscyplina.rodzaj_autora.jest_w_n
            ):
                # Sumuj tylko ilosc_udzialow bez ważenia
                dyscyplina_stats[udzial.dyscyplina_naukowa]["suma_udzialow"] += (
                    udzial.ilosc_udzialow
                )

        except Autor_Dyscyplina.DoesNotExist:
            # Jeśli nie ma przypisania dla autora, pomijamy
            continue

    # Zapisz istniejące sankcje przed usunięciem rekordów
    istniejace_sankcje = {
        obj.dyscyplina_naukowa_id: obj.sankcje
        for obj in LiczbaNDlaUczelni.objects.filter(uczelnia=uczelnia, okres=okres)
    }

    # Usuń istniejące rekordy dla uczelni w tym okresie
    LiczbaNDlaUczelni.objects.filter(uczelnia=uczelnia, okres=okres).delete()

    # Oblicz średnią i zapisz wyniki (dzielimy przez liczbę lat, które
    # minęły albo trwają; okres jeszcze niezaczęty → brak liczby N)
    liczba_lat = rok_max - rok_min + 1
    if liczba_lat <= 0:
        return

    for dyscyplina, stats in dyscyplina_stats.items():
        if stats["suma_udzialow"] > 0:
            # Średnia arytmetyczna w przeliczeniu na pełny wymiar czasu pracy
            srednia_calkowita = stats["suma_udzialow"] / liczba_lat

            # Przywróć poprzednie sankcje jeśli istniały
            sankcje = istniejace_sankcje.get(dyscyplina.pk, Decimal("0"))

            LiczbaNDlaUczelni.objects.create(
                uczelnia=uczelnia,
                dyscyplina_naukowa=dyscyplina,
                liczba_n=srednia_calkowita,
                sankcje=sankcje,
                okres=okres,
            )


def oblicz_dyscypliny_nieraportowane(uczelnia, rok=None, okres=None):
    """
    Oblicza zbiór ID dyscyplin nieraportowanych na podstawie sumy udziałów.
    Dyscyplina jest nieraportowana gdy suma udziałów < 12.

    Args:
        uczelnia: Uczelnia dla której wykonujemy obliczenia
        rok: Rok dla którego sprawdzamy (domyślnie ostatni rok okresu)
        okres: Okres ewaluacji (domyślnie okres domyślny)

    Returns:
        set: Zbiór ID dyscyplin nieraportowanych
    """
    from django.db.models import Sum

    if rok is None:
        rok = (okres or domyslny_okres()).ostatni_rok_liczenia()

    sumy = (
        udzialy_na_koniec_roku(uczelnia, rok)
        .values("dyscyplina_naukowa_id")
        .annotate(suma=Sum("ilosc_udzialow"))
    )

    return {
        item["dyscyplina_naukowa_id"]
        for item in sumy
        if item["suma"] is not None and item["suma"] < 12
    }


def dolicz_bonus_za_nieraportowana(
    uczelnia, nieraportowane_ids, rok_min=None, rok_max=None, okres=None
):
    """
    Dolicza +1 slot dla autorów z dwoma dyscyplinami, gdzie jedna jest nieraportowana.

    Warunki:
    - Autor ma dwie dyscypliny (dyscyplina_naukowa + subdyscyplina_naukowa)
    - AKTUALNA dyscyplina jest raportowana (NOT IN nieraportowane_ids)
    - INNA dyscyplina jest nieraportowana (IN nieraportowane_ids)

    Funkcja modyfikuje rekordy IloscUdzialowDlaAutoraZaCalosc dodając +1 slot
    i odpowiedni komentarz. Jeśli suma przekroczy 4.0, zostanie zredukowana do 4.0.

    Args:
        uczelnia: Uczelnia dla której wykonujemy obliczenia
        nieraportowane_ids: set ID dyscyplin nieraportowanych
        rok_min, rok_max: zakres lat ewaluacji
        okres: okres ewaluacji (domyślnie wg ``ustal_okres``)
    """
    from bpp.models import Dyscyplina_Naukowa
    from bpp.models.dyscyplina_naukowa import Autor_Dyscyplina

    okres, rok_min, rok_max = ustal_okres(okres, rok_min, rok_max)

    if not nieraportowane_ids:
        return  # Brak nieraportowanych dyscyplin - nic do zrobienia

    # Pobierz nazwy dyscyplin do komentarzy
    dyscypliny_nazwy = {
        d.pk: d.nazwa
        for d in Dyscyplina_Naukowa.objects.filter(pk__in=nieraportowane_ids)
    }

    # Dla każdego rekordu IloscUdzialowDlaAutoraZaCalosc sprawdź warunki
    for rekord in IloscUdzialowDlaAutoraZaCalosc.objects.filter(
        uczelnia=uczelnia, okres=okres
    ).select_related("autor", "dyscyplina_naukowa", "rodzaj_autora"):
        # Pobierz Autor_Dyscyplina dla tego autora (dowolny rok z zakresu)
        autor_dyscyplina = Autor_Dyscyplina.objects.filter(
            autor_id=rekord.autor_id,
            rok__gte=rok_min,
            rok__lte=rok_max,
        ).first()

        if autor_dyscyplina is None or not autor_dyscyplina.dwie_dyscypliny():
            continue

        # Ustal która dyscyplina jest "inna"
        if rekord.dyscyplina_naukowa_id == autor_dyscyplina.dyscyplina_naukowa_id:
            inna_dyscyplina_id = autor_dyscyplina.subdyscyplina_naukowa_id
        else:
            inna_dyscyplina_id = autor_dyscyplina.dyscyplina_naukowa_id

        # Sprawdź warunki dla +1
        aktualna_raportowana = rekord.dyscyplina_naukowa_id not in nieraportowane_ids
        inna_nieraportowana = inna_dyscyplina_id in nieraportowane_ids

        if aktualna_raportowana and inna_nieraportowana:
            # Dodaj +1 slot i +0.5 dla monografii
            nowa_suma = rekord.ilosc_udzialow + Decimal("1")
            nowa_suma_monografie = rekord.ilosc_udzialow_monografie + Decimal("0.5")
            komentarz = rekord.komentarz or ""
            komentarz += (
                f"<br>+1 slot (+0.5 monografie): "
                f"{dyscypliny_nazwy.get(inna_dyscyplina_id, '?')} nie-raportowana"
            )

            # Zastosuj cap do 4.0 jeśli przekroczone
            if nowa_suma > 4:
                komentarz += f"<br>Ilość udziałów zredukowana: {nowa_suma:.4f} → 4.00"
                nowa_suma = Decimal("4")
                # Proporcjonalnie zmniejsz monografie
                nowa_suma_monografie = Decimal("2")

            rekord.ilosc_udzialow = nowa_suma
            rekord.ilosc_udzialow_monografie = nowa_suma_monografie
            rekord.komentarz = komentarz
            rekord.save(
                update_fields=[
                    "ilosc_udzialow",
                    "ilosc_udzialow_monografie",
                    "komentarz",
                ]
            )


@transaction.atomic
def oblicz_sumy_udzialow_za_calosc(uczelnia, rok_min=None, rok_max=None, okres=None):
    """
    Oblicza sumę udziałów dla każdego autora, dyscypliny i rodzaju autora
    za cały okres ewaluacji, tylko dla danej uczelni.

    Tworzy osobny wpis dla każdego rodzaju autora (N, D, B, Z).
    Pomija rekordy gdzie rodzaj autora jest None.

    Args:
        uczelnia: Uczelnia dla której wykonujemy obliczenia
        rok_min: Pierwszy rok okresu ewaluacji
        rok_max: Ostatni rok okresu ewaluacji
        okres: Okres ewaluacji, do którego trafiają wyniki
    """
    from collections import defaultdict

    from bpp.models.dyscyplina_naukowa import Autor_Dyscyplina

    okres, rok_min, rok_max = ustal_okres(okres, rok_min, rok_max)

    # Wyczyść istniejące dane dla tej uczelni w tym okresie
    IloscUdzialowDlaAutoraZaCalosc.objects.filter(
        uczelnia=uczelnia, okres=okres
    ).delete()

    # Słownik do grupowania: klucz = (autor_id, dyscyplina_id, rodzaj_autora_id)
    # wartość = {'suma_udzialow': ..., 'suma_monografie': ..., 'lata': set()}
    grupy = defaultdict(
        lambda: {
            "suma_udzialow": Decimal("0"),
            "suma_monografie": Decimal("0"),
            "lata": set(),
        }
    )

    # Pobierz wszystkie udziały za okres ewaluacji dla tej uczelni
    udzialy = IloscUdzialowDlaAutoraZaRok.objects.filter(
        uczelnia=uczelnia, rok__gte=rok_min, rok__lte=rok_max
    ).select_related("autor", "dyscyplina_naukowa")

    # Dla każdego udziału znajdź rodzaj autora i zgrupuj
    for udzial in udzialy:
        try:
            autor_dyscyplina = Autor_Dyscyplina.objects.get(
                autor=udzial.autor, rok=udzial.rok
            )

            # POMIŃ rekordy gdzie rodzaj_autora jest None
            if autor_dyscyplina.rodzaj_autora is None:
                continue

            # Klucz grupowania
            klucz = (
                udzial.autor_id,
                udzial.dyscyplina_naukowa_id,
                autor_dyscyplina.rodzaj_autora_id,
            )

            # Dodaj do grupy
            grupy[klucz]["suma_udzialow"] += udzial.ilosc_udzialow
            grupy[klucz]["suma_monografie"] += udzial.ilosc_udzialow_monografie
            grupy[klucz]["lata"].add(udzial.rok)

        except Autor_Dyscyplina.DoesNotExist:
            # Brak danych Autor_Dyscyplina - pomijamy
            continue

    # Zapisz zagregowane dane
    for klucz, dane in grupy.items():
        autor_id, dyscyplina_id, rodzaj_autora_id = klucz

        # Zbuduj komentarz z latami
        lata_posortowane = sorted(dane["lata"])
        komentarz = f"Lata z danymi: {', '.join(map(str, lata_posortowane))}"

        # Zastosuj minimalną wartość 1 jeśli suma jest mniejsza niż 1
        suma_udzialow_final = dane["suma_udzialow"]
        suma_monografie_final = dane["suma_monografie"]

        if suma_udzialow_final > 0 and suma_udzialow_final < 1:
            komentarz += (
                f"<br>Ilość udziałów zaokrąglona: {suma_udzialow_final:.4f} → 1.00"
            )
            suma_udzialow_final = Decimal("1")

        if suma_monografie_final > 0 and suma_monografie_final < 1:
            komentarz += (
                "<br>Ilość udziałów za monografie zaokrąglona: "
                f"{suma_monografie_final:.4f} → 1.00"
            )
            suma_monografie_final = Decimal("1")

        if suma_udzialow_final > 4:
            komentarz += (
                f"<br>Ilość udziałów zredukowana: {suma_udzialow_final:.4f} → 4.00"
            )
            suma_udzialow_final = Decimal("4")

            suma_monografie_final_new = suma_udzialow_final / Decimal("2")
            komentarz += (
                f"<br>Ilość udziałów za monografie zredukowana: {suma_monografie_final:.4f} → "
                f"{suma_monografie_final_new:.2f}"
            )
            suma_monografie_final = suma_monografie_final_new

        # Utwórz wpis
        IloscUdzialowDlaAutoraZaCalosc.objects.create(
            autor_id=autor_id,
            dyscyplina_naukowa_id=dyscyplina_id,
            rodzaj_autora_id=rodzaj_autora_id,
            uczelnia=uczelnia,
            okres=okres,
            ilosc_udzialow=suma_udzialow_final,
            ilosc_udzialow_monografie=suma_monografie_final,
            komentarz=komentarz,
        )


def oblicz_liczbe_n_na_koniec_okresu(uczelnia, okres=None, rok=None):
    """
    Oblicza liczbę N dla każdej dyscypliny NA KONIEC OKRESU (w ostatnim roku
    okresu ewaluacji, bez zapisywania do bazy).

    Funkcja pomocnicza używana do wyświetlania liczby N na koniec okresu
    w interfejsie. Zwraca słownik {dyscyplina_id: liczba_n}.

    UWAGA: Liczy NIEWAŻONĄ sumę udziałów (bez wymiar_etatu × procent_dyscypliny),
    tylko prosta suma ilosc_udzialow z tabeli IloscUdzialowDlaAutoraZaRok.

    Args:
        okres: okres ewaluacji (domyślnie okres domyślny)
        rok: jawnie podany rok (domyślnie ostatni rok okresu albo — dla
            okresu trwającego — rok bieżący)
    """
    from collections import defaultdict

    from bpp.models.dyscyplina_naukowa import Autor_Dyscyplina

    if rok is None:
        rok = (okres or domyslny_okres()).ostatni_rok_liczenia()

    # Słownik do przechowywania sum udziałów dla każdej dyscypliny
    dyscyplina_stats = defaultdict(lambda: Decimal("0"))

    # Pobierz wszystkie udziały dla autorów w ostatnim roku dla tej uczelni
    udzialy = udzialy_na_koniec_roku(uczelnia, rok).select_related(
        "autor", "dyscyplina_naukowa"
    )

    # Dla każdego udziału sumuj nieważone udziały
    for udzial in udzialy:
        try:
            # Pobierz rodzaj autora dla autora w tym roku
            autor_dyscyplina = Autor_Dyscyplina.objects.get(autor=udzial.autor, rok=rok)

            # Tylko dla pracowników zaliczanych do liczby N
            if (
                autor_dyscyplina.rodzaj_autora
                and autor_dyscyplina.rodzaj_autora.jest_w_n
            ):
                # Sumuj tylko ilosc_udzialow bez ważenia
                dyscyplina_stats[udzial.dyscyplina_naukowa_id] += udzial.ilosc_udzialow

        except Autor_Dyscyplina.DoesNotExist:
            # Jeśli nie ma przypisania dla autora w tym roku, pomijamy
            continue

    return dict(dyscyplina_stats)


@transaction.atomic
def oblicz_liczby_n_dla_okresu(uczelnia, okres=None, rok_min=None, rok_max=None):
    """Przelicza udziały za lata, udziały za cały okres i liczbę N dla uczelni
    w okresie ewaluacji ``okres`` (domyślnie: okres domyślny wg bieżącego
    roku). Zamiast okresu można podać ``rok_min``/``rok_max`` — wtedy okres to
    ten, który zawiera ``rok_min``. Dane innych okresów i innych uczelni
    (w tym sankcje) zostają nietknięte."""
    okres, rok_min, rok_max = ustal_okres(okres, rok_min, rok_max)

    warunek_lat = dict(rok__gte=rok_min, rok__lte=rok_max)

    # Usuń tylko rekordy tej uczelni (nie mazać danych innych uczelni)
    IloscUdzialowDlaAutoraZaRok.objects.filter(
        uczelnia=uczelnia, **warunek_lat
    ).delete()

    wymiary_etatu = []

    for ad in wpisy_dyscyplin_pracownikow(uczelnia, rok_min, rok_max).filter(
        # Autor w koszu nie liczy się do N (decyzja właściciela) — przy
        # PRZELICZENIU; kosz/przywrócenie autora wymaga przeliczenia N.
        autor__deleted_at__isnull=True,
    ):
        if ad.wymiar_etatu is not None:
            wymiary_etatu.append(ad.wymiar_etatu)

        # Sprawdź czy autorowi należy liczyć sloty
        if ad.rodzaj_autora and not ad.rodzaj_autora.licz_sloty:
            # Autor typu Z (licz_sloty=False) - utwórz wpis z udziałami = 0.0
            # Dzięki temu autor będzie widoczny w tabelach, ale nie będzie
            # wliczany do liczby N
            for dyscyplina, _ in ad.policz_udzialy():
                IloscUdzialowDlaAutoraZaRok.objects.create(
                    rok=ad.rok,
                    autor=ad.autor,
                    dyscyplina_naukowa=dyscyplina,
                    uczelnia=uczelnia,
                    ilosc_udzialow=Decimal("0.0"),
                    ilosc_udzialow_monografie=Decimal("0.0"),
                    autor_dyscyplina=ad,
                )
        else:
            # Normalny autor (licz_sloty=True lub rodzaj_autora=None) —
            # oblicz rzeczywiste udziały
            for dyscyplina, ilosc_udzialow in ad.policz_udzialy():
                IloscUdzialowDlaAutoraZaRok.objects.create(
                    rok=ad.rok,
                    autor=ad.autor,
                    dyscyplina_naukowa=dyscyplina,
                    uczelnia=uczelnia,
                    ilosc_udzialow=ilosc_udzialow,
                    ilosc_udzialow_monografie=ilosc_udzialow / Decimal("2.0"),
                    autor_dyscyplina=ad,
                )

    # Krok 1: Oblicz sumy udziałów za całość (BEZ bonusu +1)
    oblicz_sumy_udzialow_za_calosc(uczelnia, rok_min, rok_max, okres=okres)

    # Krok 2: Policz średnią dla dyscyplin (BEZ bonusu!)
    oblicz_srednia_liczbe_n_dla_dyscyplin(uczelnia, rok_min, rok_max, okres=okres)

    # Krok 3: Określ dyscypliny nieraportowane (suma w ostatnim roku < 12;
    # dla okresu trwającego — w roku bieżącym)
    nieraportowane_ids = oblicz_dyscypliny_nieraportowane(
        uczelnia, min(rok_max, okres.ostatni_rok_liczenia())
    )

    # Krok 4: Doliczyć +1 slot gdzie potrzeba (NA KOŃCU - nie wpływa na średnią!)
    dolicz_bonus_za_nieraportowana(
        uczelnia, nieraportowane_ids, rok_min, rok_max, okres=okres
    )
