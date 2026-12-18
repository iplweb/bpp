# FD 669: angielskie nazwy i skróty słowników systemowych.
#
# Wypełnia TYLKO puste pola angielskie — niczego, co ktoś wpisał w panelu,
# nie nadpisuje. Pozycje spoza list (własne wpisy uczelni) zostają puste,
# więc strona angielska pokazuje dla nich wartość polską. Dopasowanie po
# polskiej nazwie (bez wielkości liter, polskich znaków i nadmiarowych
# spacji — łapie też literówki typu „czasopismie”), dyscypliny po kodzie,
# języki po kodzie BCP 47 (nazwa z biblioteki Babel), tytuły po skrócie.
# Cofnięcie migracji niczego nie zmienia.

import re
import unicodedata

from django.db import migrations

#: Tytuły: angielskie skróty przed i po nazwisku. Tu łatwo podmienić np.
#: „PhD, DSc” dla doktora habilitowanego na „dr hab.”.
SKROTY_TYTULOW = {
    "dr": ("", "PhD"),
    "dr hab.": ("", "PhD, DSc"),
    "prof. dr hab.": ("Prof.", "PhD, DSc"),
    "prof.": ("Prof.", ""),
    "mgr": ("", "MSc"),
    "mgr inż.": ("", "MSc Eng."),
    "mgr piel.": ("", "MSN"),
    "mgr położ.": ("", "MSc"),
    "lek.": ("", "MD"),
    "lek. med.": ("", "MD"),
    "lek. dent.": ("", "DDS"),
    "lek. stom.": ("", "DDS"),
    "lek. wet.": ("", "DVM"),
}

#: Tytuły: pełne nazwy angielskie (dla wariantów z dziedziną — z doklejoną
#: dziedziną, np. „Doctor of Medical Sciences”).
NAZWY_TYTULOW = {
    "dr": "Doctor",
    "dr hab.": "Habilitated Doctor",
    "prof. dr hab.": "Professor, Habilitated Doctor",
    "prof.": "Professor",
    "mgr": "Master",
    "mgr inż.": "Master of Engineering",
    "mgr piel.": "Master of Nursing",
    "mgr położ.": "Master of Midwifery",
    "lek.": "Physician",
    "lek. med.": "Medical Doctor",
    "lek. dent.": "Dentist",
    "lek. stom.": "Dentist",
    "lek. wet.": "Veterinarian",
}

#: Tytuły, które mogą mieć dopisaną dziedzinę („dr n. med.”, „dr hab. med.”).
TYTULY_Z_DZIEDZINA = ("dr", "dr hab.", "prof. dr hab.")

#: Dziedziny w skrótach tytułów → angielska nazwa (do pełnej nazwy tytułu).
DZIEDZINY_TYTULOW = {
    "n. med.": "Medical Sciences",
    "med.": "Medicine",
    "n. farm.": "Pharmaceutical Sciences",
    "farm.": "Pharmaceutical Sciences",
    "n. przyr.": "Natural Sciences",
    "przyr.": "Natural Sciences",
    "n. hum.": "Humanities",
    "hum.": "Humanities",
    "n. fiz.": "Physical Sciences",
    "n. chem.": "Chemical Sciences",
    "chem.": "Chemical Sciences",
    "n. biol.": "Biological Sciences",
    "biol.": "Biological Sciences",
    "n. rol.": "Agricultural Sciences",
    "n. wet.": "Veterinary Sciences",
    "wet.": "Veterinary Sciences",
    "n. prawnych": "Legal Sciences",
    "n. o kult. fiz.": "Physical Culture Sciences",
}

#: Skrót dziedziny bez „n.” — dozwolony po „dr hab.”/„prof. dr hab.”.
_DZIEDZINA_BEZ_N = {k for k in DZIEDZINY_TYTULOW if not k.startswith("n. ")}

#: (nazwa polska, nazwa angielska, skrót angielski albo "").
CHARAKTERY_FORMALNE = [
    ("Artykuł w czasopiśmie", "Journal article", "JA"),
    ("Broszura", "Brochure", "BR"),
    ("Czasopismo", "Journal", "J"),
    ("Dokument elektroniczny", "Electronic document", "ED"),
    ("Fragment", "Fragment", "frg"),
    ("inne", "other", "OTH"),
    ("Komentarz", "Commentary", "COM"),
    ("Książka", "Book", "B"),
    ("Książka w języku obcym", "Book in a foreign language", "BF"),
    ("Książka w języku polskim", "Book in Polish", "BP"),
    ("List do redakcji", "Letter to the editor", "L"),
    ("Patent", "Patent", "PAT"),
    ("Podręcznik akademicki", "Academic textbook", "AT"),
    ("Polski Referat Zjazdowy", "Conference paper (national)", "CPN"),
    ("Polskie streszczenie zjazdowe", "Conference abstract (national)", "CAN"),
    ("Poradnik zawodowy", "Professional guide", "PG"),
    ("Praca doktorska", "Doctoral thesis", "PhD"),
    ("Praca habilitacyjna", "Habilitation thesis", "HAB"),
    ("Projekt wynalazczy", "Invention project", "INV"),
    ("Publikacja w suplemencie", "Supplement publication", "Suppl"),
    ("Recenzja", "Review", "R"),
    (
        "Referat zjazdowy konferencji międzynarodowej",
        "Conference paper (international)",
        "CPI",
    ),
    ("Rozdział książki", "Book chapter", "CH"),
    ("Rozdział skryptu", "Chapter in lecture notes", "CHL"),
    ("Skrypt", "Lecture notes", "LN"),
    (
        "Streszczenie zjazdowe konferencji międzynarodowej",
        "Conference abstract (international)",
        "CAI",
    ),
    ("Tłumaczenie", "Translation", "TR"),
]

TYPY_KBN = [
    ("Praca oryginalna", "Original article", "OA"),
    ("Praca przeglądowa", "Review article", "RA"),
    ("Opis przypadku", "Case report", "CR"),
    ("Praca wieloośrodkowa", "Multicentre study", "MC"),
    ("praca monograficzna", "monograph", "mon"),
    ("Podręcznik akademicki", "Academic textbook", "AT"),
    ("Publikacja popularnonaukowa", "Popular science publication", "PS"),
    ("Redakcja czasopisma", "Journal editorship", "JE"),
    ("inne", "other", "000"),
]

TYPY_ODPOWIEDZIALNOSCI = [
    ("autor", "author", "auth."),
    ("autor korespondencyjny", "corresponding author", "corr. auth."),
    ("redaktor", "editor", "ed."),
    (
        "redaktor naukowy wydania polskiego",
        "scientific editor of the Polish edition",
        "sci. ed. Pol. ed.",
    ),
    ("tłumacz", "translator", "transl."),
    ("tłumacz z języka angielskiego", "translator from English", "transl. from Eng."),
    ("komentator", "commentator", "comm."),
    ("recenzent", "reviewer", "rev."),
    ("opracował", "compiled by", "comp."),
]

FUNKCJE_AUTORA = [
    ("adiunkt", "assistant professor", "asst. prof."),
    ("asystent", "assistant", "asst."),
    ("młodszy asystent", "junior assistant", "jr. asst."),
    ("starszy asystent", "senior assistant", "sr. asst."),
    ("kierownik", "head", "head"),
]

#: Języki bez kodu BCP 47 i skróty angielskie dla języków z baseline.
JEZYKI_BEZ_KODU = [
    ("brak danych", "no data", "n/a"),
    ("inny", "other", "oth."),
]
SKROTY_JEZYKOW = {
    "pl": "Pol.",
    "en": "Eng.",
    "de": "Ger.",
    "fr": "Fr.",
    "es": "Span.",
    "ru": "Rus.",
    "it": "Ital.",
}

TRYBY_OA_CIAGLE = [
    ("Otwarte czasopismo", "Open journal", ""),
    ("Otwarte repozytorium", "Open repository", ""),
    ("Otwarte repositorium", "Open repository", ""),
    ("Inne", "Other", ""),
]

TRYBY_OA_ZWARTE = [
    ("Witryna wydawcy", "Publisher's website", ""),
    ("Otwarte repozytorium", "Open repository", ""),
    ("Otwarte repositorium", "Open repository", ""),
    ("Inne", "Other", ""),
]

CZASY_UDOSTEPNIENIA_OA = [
    ("przed opublikowaniem", "before publication", ""),
    ("w momencie opublikowania", "at publication", ""),
    ("po opublikowaniu", "after publication", ""),
]

LICENCJE_OA = [
    (
        "Creative Commons - Uznanie Autorstwa (CC-BY)",
        "Creative Commons - Attribution (CC-BY)",
        "",
    ),
    (
        "Creative Commons - Uznanie Autorstwa - Na Tych Samych Warunkach (CC-BY-SA)",
        "Creative Commons - Attribution - ShareAlike (CC-BY-SA)",
        "",
    ),
    (
        "Creative Commons - Uznanie Autorstwa - Użycie niekomercyjne (CC-BY-NC);",
        "Creative Commons - Attribution - NonCommercial (CC-BY-NC)",
        "",
    ),
    (
        "Creative Commons - Uznanie Autorstwa - Użycie niekomercyjne (CC-BY-NC)",
        "Creative Commons - Attribution - NonCommercial (CC-BY-NC)",
        "",
    ),
    (
        "Creative Commons - Uznanie Autorstwa - Bez utworów zależnych (CC-BY-ND)",
        "Creative Commons - Attribution - NoDerivatives (CC-BY-ND)",
        "",
    ),
    (
        "Creative Commons - Uznanie Autorstwa - Użycie niekomercyjne - "
        "Na tych samych warunkach (CC-BY-NC-SA)",
        "Creative Commons - Attribution - NonCommercial - ShareAlike (CC-BY-NC-SA)",
        "",
    ),
    (
        "Creative Commons - Uznanie Autorstwa - Użycie niekomercyjne - "
        "Bez utworów zależnych (CC-BY-NC-ND)",
        "Creative Commons - Attribution - NonCommercial - NoDerivatives "
        "(CC-BY-NC-ND)",
        "",
    ),
    (
        "Creative Commons - Universal - Przekazanie do Domeny Publicznej (CC0 1.0)",
        "Creative Commons - Universal - Public Domain Dedication (CC0 1.0)",
        "",
    ),
    ("inna otwarta licencja", "other open licence", ""),
]

WERSJE_TEKSTU_OA = [
    ("Oryginalna wersja autorska", "Original author's version", ""),
    ("Ostateczna wersja autorska", "Final author's version", ""),
    ("Ostateczna wersja opublikowana", "Final published version", ""),
    ("Inna", "Other", ""),
]

RODZAJE_JEDNOSTEK = [
    ("Standard", "Standard", ""),
    ("Koło naukowe", "Student research group", ""),
    ("Wydział", "Faculty", ""),
]

#: Dyscypliny wg kodu (rozporządzenie z 2022 r.; także kody sprzed zmiany
#: i lokalne warianty 2.21 / 2.61).
DYSCYPLINY = {
    "1.1": "archaeology",
    "1.2": "philosophy",
    "1.3": "history",
    "1.4": "linguistics",
    "1.5": "literary studies",
    "1.6": "cultural and religious studies",
    "1.7": "art studies",
    "1.8": "ethnology and cultural anthropology",
    "1.9": "Polish studies",
    "2.1": "architecture and urban planning",
    "2.2": "automation, electronics and electrical engineering",
    "2.21": "automation, electronics, electrical engineering and space technologies",
    "2.3": "information and communication technology",
    "2.4": "biomedical engineering",
    "2.5": "chemical engineering",
    "2.6": "civil engineering and transport",
    "2.61": "civil engineering, geodesy and transport",
    "2.7": "materials engineering",
    "2.8": "mechanical engineering",
    "2.9": "environmental engineering, mining and energy",
    "2.10": "security engineering",
    "3.1": "pharmaceutical sciences",
    "3.2": "medical sciences",
    "3.3": "physical culture sciences",
    "3.4": "health sciences",
    "3.5": "medical biology",
    "4.1": "forestry",
    "4.2": "agriculture and horticulture",
    "4.3": "food and nutrition technology",
    "4.4": "veterinary medicine",
    "4.5": "animal science and fisheries",
    "5.1": "economics and finance",
    "5.2": "socio-economic geography and spatial management",
    "5.3": "security studies",
    "5.4": "social communication and media studies",
    "5.5": "political science and public administration",
    "5.6": "management and quality studies",
    "5.7": "legal sciences",
    "5.8": "sociology",
    "5.9": "pedagogy",
    "5.10": "canon law",
    "5.11": "psychology",
    "5.12": "international relations",
    "6.1": "astronomy",
    "6.2": "computer and information sciences",
    "6.3": "mathematics",
    "6.4": "biological sciences",
    "6.5": "chemical sciences",
    "6.6": "physical sciences",
    "6.7": "Earth and related environmental sciences",
    "6.8": "biotechnology",
    "7.1": "theology",
    "7.2": "biblical studies",
    "8.1": "film and theatre arts",
    "8.2": "music arts",
    "8.3": "fine arts and art conservation",
    "9.1": "family studies",
    "10.1": "veterinary medicine",
}


def klucz(tekst):
    """Polska nazwa do porównań: małe litery, bez polskich znaków i bez
    nadmiarowych spacji („Artykuł w czasopismie” = „artykul w czasopismie”)."""
    tekst = (tekst or "").strip().lower().replace("ł", "l")
    tekst = unicodedata.normalize("NFKD", tekst)
    tekst = "".join(z for z in tekst if not unicodedata.combining(z))
    return re.sub(r"\s+", " ", tekst)


def _ustaw_puste(obj, wartosci):
    """Ustaw tylko puste pola; zwraca listę zmienionych pól."""
    zmienione = []
    for pole, wartosc in wartosci.items():
        if wartosc and not getattr(obj, pole):
            setattr(obj, pole, wartosc)
            zmienione.append(pole)
    if zmienione:
        obj.save(update_fields=zmienione)
    return zmienione


def wypelnij_wg_nazwy(model, lista, ma_skrot=True):
    """Wypełnij ``nazwa_en`` (i ``skrot_en``) wg polskiej nazwy; zwraca
    liczbę zmienionych pozycji."""
    wg_klucza = {klucz(pl): (en, skrot) for pl, en, skrot in lista}
    zmienione = 0
    for obj in model.objects.all():
        dane = wg_klucza.get(klucz(obj.nazwa))
        if dane is None:
            continue
        wartosci = {"nazwa_en": dane[0]}
        if ma_skrot:
            wartosci["skrot_en"] = dane[1]
        if _ustaw_puste(obj, wartosci):
            zmienione += 1
    return zmienione


def rozbierz_tytul(skrot):
    """Skrót tytułu → ``(podstawa, dziedzina)`` wg ``SKROTY_TYTULOW`` albo
    ``None`` dla tytułów spoza reguł (np. „dr hab. inż. arch.”)."""
    s = re.sub(r"\s+", " ", (skrot or "").strip().lower())
    s = re.sub(r"\bhab(?=\s|$)", "hab.", s)  # „dr hab n. med.”
    if s == "profesor":
        s = "prof."
    if s in SKROTY_TYTULOW:
        return s, ""
    for podstawa in sorted(TYTULY_Z_DZIEDZINA, key=len, reverse=True):
        if not s.startswith(podstawa + " "):
            continue
        dziedzina = s[len(podstawa) + 1 :]
        if dziedzina.startswith("n. ") and dziedzina[3:]:
            return podstawa, dziedzina
        if podstawa != "dr" and dziedzina in _DZIEDZINA_BEZ_N:
            return podstawa, dziedzina
        return None
    return None


def wypelnij_tytuly(model):
    zmienione = 0
    for obj in model.objects.all():
        rozbior = rozbierz_tytul(obj.skrot)
        if rozbior is None:
            continue
        podstawa, dziedzina = rozbior
        przed, po = SKROTY_TYTULOW[podstawa]
        nazwa_en = NAZWY_TYTULOW[podstawa]
        if dziedzina:
            nazwa_dziedziny = DZIEDZINY_TYTULOW.get(dziedzina)
            nazwa_en = f"{nazwa_en} of {nazwa_dziedziny}" if nazwa_dziedziny else ""
        wartosci = {"nazwa_en": nazwa_en}
        if not (obj.skrot_en_przed or obj.skrot_en_po):
            # Para „przed/po” to jedna decyzja — nie uzupełniamy połowy.
            wartosci.update(skrot_en_przed=przed, skrot_en_po=po)
        if _ustaw_puste(obj, wartosci):
            zmienione += 1
    return zmienione


def wypelnij_jezyki(model):
    from babel import Locale

    nazwy = Locale("en").languages
    wg_klucza = {klucz(pl): (en, skrot) for pl, en, skrot in JEZYKI_BEZ_KODU}
    zmienione = 0
    for obj in model.objects.all():
        kod = (obj.kod_bcp47 or "").strip()
        if kod:
            kod_babel = kod.replace("-", "_")
            podstawowy = kod_babel.split("_")[0].lower()
            nazwa_en = nazwy.get(kod_babel) or nazwy.get(podstawowy) or ""
            skrot_en = SKROTY_JEZYKOW.get(kod.lower(), "")
        else:
            nazwa_en, skrot_en = wg_klucza.get(klucz(obj.nazwa), ("", ""))
        if _ustaw_puste(obj, {"nazwa_en": nazwa_en, "skrot_en": skrot_en}):
            zmienione += 1
    return zmienione


def _kod_dyscypliny(kod):
    try:
        a, b = (kod or "").strip().split(".", 1)
        return f"{int(a)}.{int(b)}"
    except ValueError:
        return ""


def wypelnij_dyscypliny(model):
    zmienione = 0
    for obj in model.objects.all():
        nazwa_en = DYSCYPLINY.get(_kod_dyscypliny(obj.kod))
        if nazwa_en and _ustaw_puste(obj, {"nazwa_en": nazwa_en}):
            zmienione += 1
    return zmienione


def wypelnij(apps):
    """Wypełnij puste angielskie nazwy wszystkich słowników; zwraca słownik
    ``{model: liczba zmienionych pozycji}``."""
    m = lambda nazwa: apps.get_model("bpp", nazwa)  # noqa: E731
    return {
        "Charakter_Formalny": wypelnij_wg_nazwy(
            m("Charakter_Formalny"), CHARAKTERY_FORMALNE
        ),
        "Typ_KBN": wypelnij_wg_nazwy(m("Typ_KBN"), TYPY_KBN),
        "Typ_Odpowiedzialnosci": wypelnij_wg_nazwy(
            m("Typ_Odpowiedzialnosci"), TYPY_ODPOWIEDZIALNOSCI
        ),
        "Funkcja_Autora": wypelnij_wg_nazwy(m("Funkcja_Autora"), FUNKCJE_AUTORA),
        "Tryb_OpenAccess_Wydawnictwo_Ciagle": wypelnij_wg_nazwy(
            m("Tryb_OpenAccess_Wydawnictwo_Ciagle"), TRYBY_OA_CIAGLE
        ),
        "Tryb_OpenAccess_Wydawnictwo_Zwarte": wypelnij_wg_nazwy(
            m("Tryb_OpenAccess_Wydawnictwo_Zwarte"), TRYBY_OA_ZWARTE
        ),
        "Czas_Udostepnienia_OpenAccess": wypelnij_wg_nazwy(
            m("Czas_Udostepnienia_OpenAccess"), CZASY_UDOSTEPNIENIA_OA
        ),
        "Licencja_OpenAccess": wypelnij_wg_nazwy(
            m("Licencja_OpenAccess"), LICENCJE_OA
        ),
        "Wersja_Tekstu_OpenAccess": wypelnij_wg_nazwy(
            m("Wersja_Tekstu_OpenAccess"), WERSJE_TEKSTU_OA
        ),
        "RodzajJednostki": wypelnij_wg_nazwy(m("RodzajJednostki"), RODZAJE_JEDNOSTEK),
        "Tytul": wypelnij_tytuly(m("Tytul")),
        "Jezyk": wypelnij_jezyki(m("Jezyk")),
        "Dyscyplina_Naukowa": wypelnij_dyscypliny(m("Dyscyplina_Naukowa")),
    }


def naprzod(apps, schema_editor):
    wypelnij(apps)


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0584_wersja_angielska_slowniki_oa_tytuly"),
    ]

    operations = [
        migrations.RunPython(naprzod, migrations.RunPython.noop),
    ]
