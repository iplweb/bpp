"""
Funkcje analizy duplikatów autorów.
"""

import logging

from bpp.models import Autor
from bpp.models.cache import Rekord
from bpp.util import zaloguj_polkniety_wyjatek
from pbn_api.models import OsobaZInstytucji

from .analysis_meta import _name_or_initial_match
from .constants import DOMYSLNE_LATA_PRIORYTETU, MAX_PEWNOSC
from .gender import Gender, plcie_sa_rozne, zgadnij_plec_autora
from .search import szukaj_kopii

logger = logging.getLogger(__name__)

_BRAK_GLOWNEGO_AUTORA = {"error": "Nie można znaleźć głównego autora"}


def _ustal_glownego_autora(osoba_z_instytucji: OsobaZInstytucji):
    """Zwraca głównego autora BPP dla OsobaZInstytucji albo ``None``.

    ``None`` oznacza, że nie udało się ustalić głównego autora (brak
    Scientist, brak rekordu w BPP albo wyjątek przy ustalaniu).
    """
    try:
        scientist = osoba_z_instytucji.personId
        if not scientist:
            return None
        glowny_autor = scientist.rekord_w_bpp
    except Exception:
        zaloguj_polkniety_wyjatek(
            "Ustalanie głównego autora z BPP dla OsobaZInstytucji "
            f"(pk={osoba_z_instytucji.pk}) w analizie duplikatów",
            logger=logger,
            do_monitoringu=True,
        )
        return None
    return glowny_autor or None


def _imiona_calkowicie_rozlaczne(glowny_autor: Autor, duplikat: Autor) -> bool:
    """HARD REJECTION: imiona zupełnie rozłączne i to NIE swap.

    Zwraca ``True`` gdy obie strony mają imiona, ale nie ma między nimi
    żadnego punktu wspólnego (pełne imię, 3-prefix, inicjał) ani wykrytej
    pełnej zamiany imię↔nazwisko. 'Jan' nie może być duplikatem 'Agnieszki'
    niezależnie od ORCID, nazwiska czy lat publikacji.
    """
    if not (duplikat.imiona and glowny_autor.imiona):
        return False

    imiona_glowny = glowny_autor.imiona.split()
    imiona_duplikat = duplikat.imiona.split()

    common = sum(
        1
        for ig in imiona_glowny
        for id_ in imiona_duplikat
        if ig.lower() == id_.lower()
    )
    similar = sum(
        1
        for ig in imiona_glowny
        for id_ in imiona_duplikat
        if len(ig) >= 3
        and len(id_) >= 3
        and ig.lower() != id_.lower()
        and (
            ig.lower().startswith(id_.lower()[:3])
            or id_.lower().startswith(ig.lower()[:3])
        )
    )
    initials_g = {ig[0].upper() for ig in imiona_glowny if ig}
    # 'J.' / 'J' / 'Jan' wszystkie dają inicjał na pierwszym znaku
    initials_d = {token[0].upper() for token in imiona_duplikat if token}
    init_count = len(initials_g & initials_d)
    # Inicjały też liczone do swap-detection: 'Jan Kowalski' ↔ 'Kowalski J.'
    # (database swap z inicjałem) musi przejść.
    swap = (
        bool(duplikat.nazwisko)
        and bool(glowny_autor.nazwisko)
        and any(_name_or_initial_match(duplikat.nazwisko, ig) for ig in imiona_glowny)
        and any(
            _name_or_initial_match(glowny_autor.nazwisko, id_)
            for id_ in imiona_duplikat
        )
    )
    return common == 0 and similar == 0 and init_count == 0 and not swap


def _ocena_plci(
    glowny_autor: Autor, plec_glowny: Gender, duplikat: Autor
) -> tuple[int, list[str]]:
    """Jeśli płcie są na pewno różne, to NIE mogą być duplikatami."""
    plec_duplikat = zgadnij_plec_autora(duplikat.imiona, duplikat.plec)
    if not plcie_sa_rozne(plec_glowny, plec_duplikat):
        return 0, []

    plec_glowny_str = "mężczyzna" if plec_glowny == Gender.MALE else "kobieta"
    plec_duplikat_str = "mężczyzna" if plec_duplikat == Gender.MALE else "kobieta"
    # Bardzo silna kara - praktycznie wyklucza duplikat
    return -100, [
        f"RÓŻNA PŁEĆ: główny autor to {plec_glowny_str} "
        f"({glowny_autor.imiona or '?'}), "
        f"duplikat to {plec_duplikat_str} ({duplikat.imiona or '?'}) "
        "- NIE MOGĄ być tą samą osobą"
    ]


def _ocena_liczby_publikacji(
    glowny_autor: Autor, duplikat: Autor
) -> tuple[int, list[str]]:
    """Autorzy z wieloma publikacjami rzadziej są duplikatami."""
    publikacje_duplikat = Rekord.objects.prace_autora(duplikat).count()
    publikacje_glowny = Rekord.objects.prace_autora(glowny_autor).count()

    if publikacje_duplikat > publikacje_glowny and publikacje_duplikat > 3:
        return -30, [
            f"duplikat ma więcej publikacji ({publikacje_duplikat}) niż główny "
            f"({publikacje_glowny}) - prawdopodobnie NIE jest duplikatem"
        ]
    if publikacje_duplikat > 10:
        return -20, [
            f"wiele publikacji ({publikacje_duplikat}) - mało prawdopodobny duplikat"
        ]
    if publikacje_duplikat > 5:
        return -10, [f"średnio publikacji ({publikacje_duplikat}) - możliwy duplikat"]
    # publikacje_duplikat <= 5
    return 10, [f"mało publikacji ({publikacje_duplikat}) - prawdopodobny duplikat"]


def _ocena_tytulu(glowny_autor: Autor, duplikat: Autor) -> tuple[int, list[str]]:
    """Analiza tytułu naukowego."""
    if not duplikat.tytul and glowny_autor.tytul:
        return 15, ["brak tytułu naukowego - prawdopodobny duplikat"]
    if duplikat.tytul and glowny_autor.tytul:
        if duplikat.tytul == glowny_autor.tytul:
            return 10, ["identyczny tytuł naukowy"]
        return -15, ["różny tytuł naukowy - mniej prawdopodobny duplikat"]
    return 0, []


def _ocena_orcid(glowny_autor: Autor, duplikat: Autor) -> tuple[int, list[str]]:
    """Analiza ORCID."""
    if not duplikat.orcid and glowny_autor.orcid:
        return 15, ["brak ORCID - prawdopodobny duplikat"]
    if duplikat.orcid and glowny_autor.orcid:
        if duplikat.orcid == glowny_autor.orcid:
            return 50, ["identyczny ORCID - to ten sam autor"]
        return -50, ["różny ORCID - to różni autorzy"]
    return 0, []


def _ocena_nazwiska(glowny_autor: Autor, duplikat: Autor) -> tuple[int, list[str]]:
    """Analiza nazwiska."""
    if not (duplikat.nazwisko and glowny_autor.nazwisko):
        return 0, []
    dup = duplikat.nazwisko.lower()
    glw = glowny_autor.nazwisko.lower()
    if dup == glw:
        return 40, ["identyczne nazwisko"]
    if glw in dup or dup in glw:
        return 30, ["podobne nazwisko"]
    return 0, []


def _poprzednie_set(poprzednie_nazwiska: str | None) -> set[str]:
    """Zbiór znormalizowanych (strip+lower) członów listy CSV poprzednich nazwisk."""
    if not poprzednie_nazwiska:
        return set()
    return {p.strip().lower() for p in poprzednie_nazwiska.split(",") if p.strip()}


def _ocena_poprzednich_nazwisk(
    glowny_autor: Autor, duplikat: Autor
) -> tuple[int, list[str]]:
    """Analiza poprzednich nazwisk (FD#407).

    Nazwisko jednego autora figuruje w poprzednich nazwiskach drugiego (zmiana
    nazwiska: panieńskie → po mężu, dwuczłonowe → jednoczłonowe) albo obaj mają
    wspólne poprzednie nazwisko.
    """
    glw_naz = (glowny_autor.nazwisko or "").strip().lower()
    dup_naz = (duplikat.nazwisko or "").strip().lower()
    glw_prev = _poprzednie_set(glowny_autor.poprzednie_nazwiska)
    dup_prev = _poprzednie_set(duplikat.poprzednie_nazwiska)

    if (glw_naz and glw_naz in dup_prev) or (dup_naz and dup_naz in glw_prev):
        return 40, ["nazwisko figuruje w poprzednich nazwiskach drugiego autora"]
    wspolne = glw_prev & dup_prev
    if wspolne:
        return 35, [f"wspólne poprzednie nazwisko ({', '.join(sorted(wspolne))})"]
    return 0, []


def _ocena_zamiany_imienia_nazwiska(
    glowny_autor: Autor, duplikat: Autor
) -> tuple[int, list[str]]:
    """Analiza zamiany imienia z nazwiskiem (name-surname swap detection).

    Punktuje tylko pełną zamianę (OBE strony muszą się zgadzać) - dokładnie
    LUB jako inicjał (np. 'J.' do 'Jan'). Częściowa zamiana nie istnieje.
    """
    if not (
        duplikat.nazwisko
        and duplikat.imiona
        and glowny_autor.nazwisko
        and glowny_autor.imiona
    ):
        return 0, []

    imiona_glowny = glowny_autor.imiona.split()
    imiona_duplikat = duplikat.imiona.split()

    zamiana_nazwisko_duplikat = any(
        _name_or_initial_match(duplikat.nazwisko, imie_g) for imie_g in imiona_glowny
    )
    zamiana_nazwisko_glowny = any(
        _name_or_initial_match(glowny_autor.nazwisko, imie_d)
        for imie_d in imiona_duplikat
    )

    if zamiana_nazwisko_duplikat and zamiana_nazwisko_glowny:
        return 50, [
            f"wykryto pełną zamianę imienia z nazwiskiem "
            f"('{glowny_autor.nazwisko} {glowny_autor.imiona}' ↔ "
            f"'{duplikat.nazwisko} {duplikat.imiona}')"
        ]
    return 0, []


def _inicjaly_duplikatu(imiona: str) -> list[str]:
    """Wyodrębnia inicjały z duplikatu (obsługa 'J.', 'J. M.', 'Jan M.' itp.)."""
    inicjaly = []
    for token in imiona.split():
        if len(token) == 1 or (len(token) == 2 and token.endswith(".")):
            # To jest inicjał
            inicjaly.append(token[0].upper())
        elif len(token) > 1 and not token.endswith("."):
            # To jest pełne imię
            inicjaly.append(token[0].upper())
    return inicjaly


def _ocena_imion(glowny_autor: Autor, duplikat: Autor) -> tuple[int, list[str]]:
    """Analiza imion: dokładne dopasowania, podobne imiona, inicjały."""
    if not glowny_autor.imiona:
        return 0, []
    if not duplikat.imiona:
        return 10, ["brak imion w duplikacie"]

    imiona_glowny = glowny_autor.imiona.split()
    imiona_duplikat = duplikat.imiona.split()

    pewnosc = 0
    powody: list[str] = []

    dokladne_dopasowania = sum(
        1
        for imie_g in imiona_glowny
        for imie_d in imiona_duplikat
        if imie_g.lower() == imie_d.lower()
    )
    if dokladne_dopasowania > 0:
        powody.append(f"wspólne imię ({dokladne_dopasowania})")
        pewnosc += 30 * dokladne_dopasowania

    podobne_dopasowania = sum(
        1
        for imie_g in imiona_glowny
        for imie_d in imiona_duplikat
        if len(imie_g) >= 3
        and len(imie_d) >= 3
        and (
            imie_g.lower().startswith(imie_d.lower()[:3])
            or imie_d.lower().startswith(imie_g.lower()[:3])
        )
        and imie_g.lower() != imie_d.lower()
    )
    if podobne_dopasowania > 0:
        powody.append(f"podobne imię ({podobne_dopasowania})")
        pewnosc += 15 * podobne_dopasowania

    inicjaly_glowny = [imie[0].upper() for imie in imiona_glowny if len(imie) > 0]
    inicjaly_duplikat = _inicjaly_duplikatu(duplikat.imiona)
    dopasowania_inicjalow = sum(
        1
        for inicjal_g in inicjaly_glowny
        for inicjal_d in inicjaly_duplikat
        if inicjal_g == inicjal_d
    )
    if dopasowania_inicjalow > 0:
        powody.append(f"pasujące inicjały ({dopasowania_inicjalow})")
        pewnosc += 5 * dopasowania_inicjalow

    return pewnosc, powody


def _lata_publikacji(autor: Autor) -> set:
    return set(
        Rekord.objects.prace_autora(autor)
        .filter(rok__isnull=False)
        .values_list("rok", flat=True)
    )


def _ocena_temporalna(glowny_autor: Autor, duplikat: Autor) -> tuple[int, list[str]]:
    """Analiza temporalna - porównanie lat publikacji."""
    lata_glowny = _lata_publikacji(glowny_autor)
    lata_duplikat = _lata_publikacji(duplikat)

    if not (lata_glowny and lata_duplikat):
        return 0, []

    wspolne_lata = lata_glowny & lata_duplikat
    if wspolne_lata:
        return 20, [f"wspólne lata publikacji: {sorted(wspolne_lata)}"]

    min_odleglosc = min(
        abs(rok_glowny - rok_duplikat)
        for rok_glowny in lata_glowny
        for rok_duplikat in lata_duplikat
    )
    if min_odleglosc <= 2:
        return 15, [
            f"bliskie lata publikacji (różnica {min_odleglosc} lat) "
            "- prawdopodobny duplikat"
        ]
    if min_odleglosc <= 7:
        return -5, [
            f"średnia odległość lat publikacji ({min_odleglosc} lat) - możliwy duplikat"
        ]
    return -20, [
        f"duża odległość lat publikacji ({min_odleglosc} lat) "
        "- mało prawdopodobny duplikat"
    ]


#: Premia za potwierdzenie w PBN — wystarcza, żeby pewność doszła do 100%
#: przy typowym zestawie pozostałych przesłanek.
PREMIA_PBN_POTWIERDZA = MAX_PEWNOSC

#: Początek powodu podobieństwa (mapuje się na zieloną ikonę w widoku).
PBN_POTWIERDZA = "PBN potwierdza"


def _pbn_uid_prac_autora(autor: Autor) -> dict[str, set[tuple]]:
    """``{pbn_uid publikacji: {(model powiązania, pk rekordu BPP)}}`` dla prac
    ``autor`` (wydawnictwa ciągłe i zwarte mające odpowiednik w PBN)."""
    from bpp.models import Wydawnictwo_Ciagle_Autor, Wydawnictwo_Zwarte_Autor

    ret: dict[str, set[tuple]] = {}
    for model in (Wydawnictwo_Ciagle_Autor, Wydawnictwo_Zwarte_Autor):
        pary = (
            model.objects.filter(autor=autor, rekord__pbn_uid_id__isnull=False)
            .values_list("rekord__pbn_uid_id", "rekord_id")
            .distinct()
        )
        for pbn_uid, rekord_id in pary:
            ret.setdefault(str(pbn_uid), set()).add((model, rekord_id))
    return ret


def _rekordy_glownego(glowny_autor: Autor, prace) -> set[tuple]:
    """Te z par ``(model powiązania, pk rekordu)`` w ``prace``, w których
    główny autor jest też (osobno) autorem — jedno zapytanie na model."""
    wszystkie = set().union(*prace.values())
    ret = set()
    for model in {model for model, _ in wszystkie}:
        pk_rekordow = [pk for m, pk in wszystkie if m is model]
        ret.update(
            (model, pk)
            for pk in model.objects.filter(
                autor=glowny_autor, rekord_id__in=pk_rekordow
            ).values_list("rekord_id", flat=True)
        )
    return ret


def _ocena_pbn(glowny_autor: Autor, duplikat: Autor) -> tuple[int, list[str]]:
    """Czy PBN przypisuje prace duplikatu do osoby głównego autora (FD#727).

    Typowy przypadek: PBN nie rozpoznał autora przy zgłoszeniu publikacji
    i założył dla niego pusty rekord osoby; import z PBN utworzył z niego
    osobnego autora w BPP. Później w PBN publikację przypięto do właściwej
    osoby (z POL-on), a w BPP została pod duplikatem.

    Potwierdzenie = co najmniej jedna praca duplikatu, której aktualna wersja
    w PBN wymienia osobę głównego autora, a nie osobę duplikatu, i żadna
    praca duplikatu nie wskazuje w PBN wprost na osobę duplikatu. Prace,
    w których główny autor jest też osobno autorem, nie liczą się (dwie
    różne osoby o tym samym nazwisku w jednej pracy). Różne ORCID-y
    wykluczają premię; pewnie różna płeć też (sprawdza to
    ``_analizuj_duplikat``, który wtedy tej oceny nie woła). Duplikat musi mieć własny identyfikator osoby
    w PBN (u FD#727 to pusty rekord osoby) — bez niego nie da się
    sprawdzić, czy PBN nie wymienia go w tej pracy pod innym rekordem.
    """
    from pbn_api.models import Publication

    if not glowny_autor.pbn_uid_id or not duplikat.pbn_uid_id:
        return 0, []
    if glowny_autor.orcid and duplikat.orcid and glowny_autor.orcid != duplikat.orcid:
        return 0, []

    prace = _pbn_uid_prac_autora(duplikat)
    if not prace:
        return 0, []

    uid_glownego = str(glowny_autor.pbn_uid_id)
    uid_duplikatu = str(duplikat.pbn_uid_id)
    if uid_duplikatu == uid_glownego:
        # Oba rekordy wskazują tę samą osobę w PBN — to inna sytuacja niż
        # FD#727 (pusty rekord osoby); tej oceny tu nie stosujemy.
        return 0, []

    rekordy_glownego = _rekordy_glownego(glowny_autor, prace)
    potwierdzone = 0
    publikacje = Publication.objects.filter(pk__in=prace.keys()).only("pk", "versions")
    for publikacja in publikacje:
        osoby = publikacja.identyfikatory_osob
        if uid_duplikatu in osoby:
            # PBN wprost przypisuje tę pracę osobie duplikatu — brak premii.
            return 0, []
        if uid_glownego not in osoby or prace[publikacja.pk] & rekordy_glownego:
            continue
        potwierdzone += 1

    if not potwierdzone:
        return 0, []

    return PREMIA_PBN_POTWIERDZA, [
        f"{PBN_POTWIERDZA}: praca duplikatu przypisana w PBN do głównego "
        f"autora ({potwierdzone} z {len(prace)} prac w PBN) - to ten sam autor"
    ]


# Kolejność MA znaczenie - definiuje kolejność wpisów w "powody_podobienstwa".
_OCENY = (
    _ocena_pbn,
    _ocena_liczby_publikacji,
    _ocena_tytulu,
    _ocena_orcid,
    _ocena_nazwiska,
    _ocena_poprzednich_nazwisk,
    _ocena_zamiany_imienia_nazwiska,
    _ocena_imion,
    _ocena_temporalna,
)


def _analizuj_duplikat(
    glowny_autor: Autor, plec_glowny: Gender, duplikat: Autor
) -> dict | None:
    """Zwraca słownik analizy pojedynczego duplikatu albo ``None``.

    ``None`` oznacza hard rejection (imiona całkowicie rozłączne).
    """
    if _imiona_calkowicie_rozlaczne(glowny_autor, duplikat):
        return None

    analiza = {"autor": duplikat, "powody_podobienstwa": [], "pewnosc": 0}  # 0-100%

    ocena_plci = _ocena_plci(glowny_autor, plec_glowny, duplikat)
    rozne_plcie = ocena_plci[0] < 0
    oceny = [ocena_plci]
    oceny += [
        ocena(glowny_autor, duplikat)
        for ocena in _OCENY
        # Pewnie różna płeć wyklucza premię PBN: praca błędnie przypięta
        # w PBN krewnemu o tym samym nazwisku (Marian/Maria) dawałaby inaczej
        # 100% i pozwalała scalić dwie różne osoby automatycznie.
        if not (rozne_plcie and ocena is _ocena_pbn)
    ]

    for delta, powody in oceny:
        analiza["pewnosc"] += delta
        analiza["powody_podobienstwa"].extend(powody)

    return analiza


def analiza_duplikatow(osoba_z_instytucji: OsobaZInstytucji) -> dict:
    """
    Przeprowadza szczegółową analizę znalezionych duplikatów.

    Args:
        osoba_z_instytucji: Obiekt OsobaZInstytucji jako punkt odniesienia

    Returns:
        dict: Słownik z analizą duplikatów zawierający:
            - glowny_autor: główny autor z BPP
            - duplikaty: lista znalezionych duplikatów
            - analiza: szczegółowa analiza każdego duplikatu
    """
    glowny_autor = _ustal_glownego_autora(osoba_z_instytucji)
    if glowny_autor is None:
        return dict(_BRAK_GLOWNEGO_AUTORA)

    duplikaty = szukaj_kopii(osoba_z_instytucji)

    # Zgadnij płeć głównego autora (raz, przed pętlą)
    plec_glowny = zgadnij_plec_autora(glowny_autor.imiona, glowny_autor.plec)

    analiza_duplikatow_lista = [
        analiza
        for duplikat in duplikaty
        if (analiza := _analizuj_duplikat(glowny_autor, plec_glowny, duplikat))
        is not None
    ]

    # Sortuj duplikaty według pewności
    analiza_duplikatow_lista.sort(key=lambda x: x["pewnosc"], reverse=True)

    return {
        "glowny_autor": glowny_autor,
        "duplikaty": duplikaty,
        "analiza": analiza_duplikatow_lista,
        "ilosc_duplikatow": duplikaty.count(),
    }


def autor_ma_publikacje_z_lat(
    autor: Autor,
    lata_od: int = DOMYSLNE_LATA_PRIORYTETU[0],
    lata_do: int = DOMYSLNE_LATA_PRIORYTETU[1],
) -> bool:
    """
    Sprawdza czy autor ma publikacje z określonego zakresu lat.

    Args:
        autor: Obiekt Autor do sprawdzenia
        lata_od: Rok początkowy (zwykle początek wybranego okresu ewaluacji)
        lata_do: Rok końcowy (zwykle koniec wybranego okresu ewaluacji)

    Returns:
        bool: True jeśli autor ma publikacje z tego okresu, False w przeciwnym przypadku
    """
    return (
        Rekord.objects.prace_autora(autor)
        .filter(rok__gte=lata_od, rok__lte=lata_do)
        .exists()
    )
