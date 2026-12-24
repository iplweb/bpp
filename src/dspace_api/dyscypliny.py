"""Dyscypliny rekordu BPP → wartości słownika ``dyscypliny`` w DSpace.

Instalacje dspace-iplweb mają słownik kontrolowany ``dyscypliny``
(``config/controlled-vocabularies/dyscypliny.xml``): klasyfikacja dziedzin
i dyscyplin z rozporządzenia z 11 października 2022 r. (Dz.U. 2022 poz. 2202,
ze zm.; 10 dziedzin, 55 dyscyplin). Formularz DSpace zapisuje wybraną
dyscyplinę w ``dc.subject`` jako „<dziedzina>::<dyscyplina>” (etykiety
węzłów, ``hierarchy.store``), a przeglądanie ``/browse/dyscypliny`` szuka
dokładnie tej wartości — więc wysyłamy ją co do znaku.

Tłumaczymy po kodzie, nie po nazwie (nazwy w bazach uczelni bywają stare
albo zmienione). BPP trzyma kod dyscypliny PBN („1.3” = PBN 103), który nie
jest kodem POL-on (``DS010103N``) i nie da się go z niego wyprowadzić regułą
(np. PBN 601 astronomia = ``DS010607N``) — stąd tabela
:data:`KOD_BPP_DO_POLON` ze słownika dyscyplin PBN ważnego od 2022-11-11.

Tabele są kopią ``dyscypliny.xml`` z dspace-iplweb; spójność z kopią pliku
(``tests/dane/dyscypliny.xml``) i ze słownikiem PBN pilnują testy
``dspace_api/tests/test_dyscypliny.py``.
"""

import logging

logger = logging.getLogger(__name__)

#: Separator poziomów hierarchii w wartości (DSpace: ``hierarchy.delimiter``).
SEPARATOR = "::"

#: Dziedziny: id węzła w ``dyscypliny.xml`` → etykieta.
DZIEDZINY_2022 = {
    "dziedzina-01": "Dziedzina nauk humanistycznych",
    "dziedzina-02": "Dziedzina nauk inżynieryjno-technicznych",
    "dziedzina-03": "Dziedzina nauk medycznych i nauk o zdrowiu",
    "dziedzina-04": "Dziedzina nauk o rodzinie",
    "dziedzina-05": "Dziedzina nauk rolniczych",
    "dziedzina-06": "Dziedzina nauk społecznych",
    "dziedzina-07": "Dziedzina nauk ścisłych i przyrodniczych",
    "dziedzina-08": "Dziedzina nauk teologicznych",
    "dziedzina-09": "Dziedzina nauk weterynaryjnych",
    "dziedzina-10": "Dziedzina sztuki",
}

#: Dyscypliny: kod POL-on (id węzła) → (id dziedziny, etykieta).
DYSCYPLINY_2022 = {
    # Dziedzina nauk humanistycznych
    "DS010101N": ("dziedzina-01", "archeologia"),
    "DS010108N": ("dziedzina-01", "etnologia i antropologia kulturowa"),
    "DS010102N": ("dziedzina-01", "filozofia"),
    "DS010103N": ("dziedzina-01", "historia"),
    "DS010104N": ("dziedzina-01", "językoznawstwo"),
    "DS010105N": ("dziedzina-01", "literaturoznawstwo"),
    "DS010106N": ("dziedzina-01", "nauki o kulturze i religii"),
    "DS010107N": ("dziedzina-01", "nauki o sztuce"),
    "DS010109N": ("dziedzina-01", "polonistyka"),
    # Dziedzina nauk inżynieryjno-technicznych
    "DS010201N": ("dziedzina-02", "architektura i urbanistyka"),
    "DS010213N": (
        "dziedzina-02",
        "automatyka, elektronika, elektrotechnika i technologie kosmiczne",
    ),
    "DS010204N": ("dziedzina-02", "informatyka techniczna i telekomunikacja"),
    "DS010210N": ("dziedzina-02", "inżynieria bezpieczeństwa"),
    "DS010202N": ("dziedzina-02", "inżynieria biomedyczna"),
    "DS010205N": ("dziedzina-02", "inżynieria chemiczna"),
    "DS010212N": ("dziedzina-02", "inżynieria lądowa, geodezja i transport"),
    "DS010207N": ("dziedzina-02", "inżynieria materiałowa"),
    "DS010208N": ("dziedzina-02", "inżynieria mechaniczna"),
    "DS010209N": ("dziedzina-02", "inżynieria środowiska, górnictwo i energetyka"),
    # Dziedzina nauk medycznych i nauk o zdrowiu
    "DS010305N": ("dziedzina-03", "biologia medyczna"),
    "DS010301N": ("dziedzina-03", "nauki farmaceutyczne"),
    "DS010304N": ("dziedzina-03", "nauki medyczne"),
    "DS010302N": ("dziedzina-03", "nauki o kulturze fizycznej"),
    "DS010303N": ("dziedzina-03", "nauki o zdrowiu"),
    # Dziedzina nauk o rodzinie
    "DS010901N": ("dziedzina-04", "nauki o rodzinie"),
    # Dziedzina nauk rolniczych
    "DS010405N": ("dziedzina-05", "nauki leśne"),
    "DS010401N": ("dziedzina-05", "rolnictwo i ogrodnictwo"),
    "DS010402N": ("dziedzina-05", "technologia żywności i żywienia"),
    "DS010404N": ("dziedzina-05", "zootechnika i rybactwo"),
    # Dziedzina nauk społecznych
    "DS010501N": ("dziedzina-06", "ekonomia i finanse"),
    "DS010502N": (
        "dziedzina-06",
        "geografia społeczno-ekonomiczna i gospodarka przestrzenna",
    ),
    "DS010503N": ("dziedzina-06", "nauki o bezpieczeństwie"),
    "DS010504N": ("dziedzina-06", "nauki o komunikacji społecznej i mediach"),
    "DS010505N": ("dziedzina-06", "nauki o polityce i administracji"),
    "DS010506N": ("dziedzina-06", "nauki o zarządzaniu i jakości"),
    "DS010507N": ("dziedzina-06", "nauki prawne"),
    "DS010508N": ("dziedzina-06", "nauki socjologiczne"),
    "DS010509N": ("dziedzina-06", "pedagogika"),
    "DS010510N": ("dziedzina-06", "prawo kanoniczne"),
    "DS010511N": ("dziedzina-06", "psychologia"),
    "DS010512N": ("dziedzina-06", "stosunki międzynarodowe"),
    # Dziedzina nauk ścisłych i przyrodniczych
    "DS010607N": ("dziedzina-07", "astronomia"),
    "DS010608N": ("dziedzina-07", "biotechnologia"),
    "DS010601N": ("dziedzina-07", "informatyka"),
    "DS010602N": ("dziedzina-07", "matematyka"),
    "DS010603N": ("dziedzina-07", "nauki biologiczne"),
    "DS010604N": ("dziedzina-07", "nauki chemiczne"),
    "DS010605N": ("dziedzina-07", "nauki fizyczne"),
    "DS010606N": ("dziedzina-07", "nauki o Ziemi i środowisku"),
    # Dziedzina nauk teologicznych
    "DS010702N": ("dziedzina-08", "nauki biblijne"),
    "DS010701N": ("dziedzina-08", "nauki teologiczne"),
    # Dziedzina nauk weterynaryjnych
    "DS011001N": ("dziedzina-09", "weterynaria"),
    # Dziedzina sztuki
    "DS010801N": ("dziedzina-10", "sztuki filmowe i teatralne"),
    "DS010802N": ("dziedzina-10", "sztuki muzyczne"),
    "DS010803N": ("dziedzina-10", "sztuki plastyczne i konserwacja dzieł sztuki"),
}

#: Kod dyscypliny w BPP (kod PBN po ``normalize_kod_dyscypliny``) → kod
#: POL-on, wg słownika dyscyplin PBN ważnego od 2022-11-11.
KOD_BPP_DO_POLON = {
    "1.1": "DS010101N",  # archeologia
    "1.2": "DS010102N",  # filozofia
    "1.3": "DS010103N",  # historia
    "1.4": "DS010104N",  # językoznawstwo
    "1.5": "DS010105N",  # literaturoznawstwo
    "1.6": "DS010106N",  # nauki o kulturze i religii
    "1.7": "DS010107N",  # nauki o sztuce
    "1.8": "DS010108N",  # etnologia i antropologia kulturowa
    "1.9": "DS010109N",  # polonistyka
    "2.1": "DS010201N",  # architektura i urbanistyka
    "2.3": "DS010204N",  # informatyka techniczna i telekomunikacja
    "2.4": "DS010202N",  # inżynieria biomedyczna
    "2.5": "DS010205N",  # inżynieria chemiczna
    "2.7": "DS010207N",  # inżynieria materiałowa
    "2.8": "DS010208N",  # inżynieria mechaniczna
    "2.9": "DS010209N",  # inżynieria środowiska, górnictwo i energetyka
    "2.10": "DS010210N",  # inżynieria bezpieczeństwa
    "2.21": "DS010213N",  # automatyka, … technologie kosmiczne
    "2.61": "DS010212N",  # inżynieria lądowa, geodezja i transport
    "3.1": "DS010301N",  # nauki farmaceutyczne
    "3.2": "DS010304N",  # nauki medyczne
    "3.3": "DS010302N",  # nauki o kulturze fizycznej
    "3.4": "DS010303N",  # nauki o zdrowiu
    "3.5": "DS010305N",  # biologia medyczna
    "4.1": "DS010405N",  # nauki leśne
    "4.2": "DS010401N",  # rolnictwo i ogrodnictwo
    "4.3": "DS010402N",  # technologia żywności i żywienia
    "4.5": "DS010404N",  # zootechnika i rybactwo
    "5.1": "DS010501N",  # ekonomia i finanse
    "5.2": "DS010502N",  # geografia społeczno-ekonomiczna i gospodarka przestrzenna
    "5.3": "DS010503N",  # nauki o bezpieczeństwie
    "5.4": "DS010504N",  # nauki o komunikacji społecznej i mediach
    "5.5": "DS010505N",  # nauki o polityce i administracji
    "5.6": "DS010506N",  # nauki o zarządzaniu i jakości
    "5.7": "DS010507N",  # nauki prawne
    "5.8": "DS010508N",  # nauki socjologiczne
    "5.9": "DS010509N",  # pedagogika
    "5.10": "DS010510N",  # prawo kanoniczne
    "5.11": "DS010511N",  # psychologia
    "5.12": "DS010512N",  # stosunki międzynarodowe
    "6.1": "DS010607N",  # astronomia
    "6.2": "DS010601N",  # informatyka
    "6.3": "DS010602N",  # matematyka
    "6.4": "DS010603N",  # nauki biologiczne
    "6.5": "DS010604N",  # nauki chemiczne
    "6.6": "DS010605N",  # nauki fizyczne
    "6.7": "DS010606N",  # nauki o Ziemi i środowisku
    "6.8": "DS010608N",  # biotechnologia
    "7.1": "DS010701N",  # nauki teologiczne
    "7.2": "DS010702N",  # nauki biblijne
    "8.1": "DS010801N",  # sztuki filmowe i teatralne
    "8.2": "DS010802N",  # sztuki muzyczne
    "8.3": "DS010803N",  # sztuki plastyczne i konserwacja dzieł sztuki
    "9.1": "DS010901N",  # nauki o rodzinie
    "10.1": "DS011001N",  # weterynaria
    # Dyscypliny z klasyfikacji 2018 r., których kontynuacją jest dyscyplina
    # z 2022 r. (zmieniona nazwa/zakres albo przeniesienie do nowej
    # dziedziny). Uczelnie zwykle mają w BPP jeden wpis na obie i tłumaczą
    # go do PBN per rok, więc bez tego prace z tych dyscyplin nie dostałyby
    # dyscypliny wcale. „Ochrona dziedzictwa i konserwacja zabytków” (2.11,
    # uchylona w 2023 r.) nie ma jednoznacznego następcy — pomijamy ją.
    "2.2": "DS010213N",  # automatyka, elektronika i elektrotechnika
    "2.6": "DS010212N",  # inżynieria lądowa i transport
    "4.4": "DS011001N",  # weterynaria (wcześniej w naukach rolniczych)
}


def wartosc_dspace(kod):
    """„<dziedzina>::<dyscyplina>” dla kodu dyscypliny BPP albo ``None``,
    gdy kod nie odpowiada żadnej dyscyplinie klasyfikacji 2022."""
    polon = KOD_BPP_DO_POLON.get((kod or "").strip())
    if polon is None:
        return None
    dziedzina, dyscyplina = DYSCYPLINY_2022[polon]
    return f"{DZIEDZINY_2022[dziedzina]}{SEPARATOR}{dyscyplina}"


def dyscypliny_rekordu(rec):
    """Unikalne wartości dyscyplin autorów rekordu, w kolejności autorów.

    Bierze dyscypliny przypięte (jak eksport do PBN i liczenie punktów);
    dyscyplinę spoza klasyfikacji 2022 pomija."""
    # Prace doktorskie i habilitacyjne mają atrapę ``autorzy_set`` (lista
    # z jednym autorem, bez dyscyplin) — tylko prawdziwy manager się liczy.
    autorzy_set = getattr(rec, "autorzy_set", None)
    if not hasattr(autorzy_set, "model") or not getattr(rec, "pk", None):
        return []
    wynik = []
    qs = (
        autorzy_set.filter(przypieta=True)
        .exclude(dyscyplina_naukowa=None)
        .select_related("dyscyplina_naukowa")
        .order_by("kolejnosc")
    )
    for powiazanie in qs:
        dyscyplina = powiazanie.dyscyplina_naukowa
        wartosc = wartosc_dspace(dyscyplina.kod)
        if wartosc is None:
            logger.debug(
                "Dyscyplina %s spoza klasyfikacji 2022 — nie wysyłam do DSpace",
                dyscyplina,
            )
            continue
        if wartosc not in wynik:
            wynik.append(wartosc)
    return wynik
