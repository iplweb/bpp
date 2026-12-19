# FD 669: angielskie nazwy dla słowników spoza listy z 0586 — typy
# odpowiedzialności i funkcje autorów, które uczelnie dopisały same
# (zebrane z instalacji w grudniu 2026), oraz obce jednostki
# („Obca jednostka UAFM” → „External unit UAFM”).
#
# Jak w 0586: wypełnia TYLKO puste pola angielskie, dopasowanie po polskiej
# nazwie bez wielkości liter, polskich znaków i nadmiarowych spacji.
# Cofnięcie migracji niczego nie zmienia.

import importlib
import re

from django.db import migrations

_0586 = importlib.import_module("bpp.migrations.0586_wersja_angielska_slowniki_dane")
klucz = _0586.klucz
_ustaw_puste = _0586._ustaw_puste
wypelnij_wg_nazwy = _0586.wypelnij_wg_nazwy

#: (nazwa polska, nazwa angielska, skrót angielski albo "").
TYPY_ODPOWIEDZIALNOSCI = [
    ("ekspert", "expert", "expert"),
    ("konsultant naukowy", "scientific consultant", "sci. cons."),
    ("opiekun naukowy", "scientific supervisor", "sci. supv."),
    ("opracowanie graficzne", "graphic design", "graph. des."),
    ("redaktor naukowy", "scientific editor", "sci. ed."),
    ("typ nieokreślony", "unspecified", ""),
    ("współpraca", "collaboration", "collab."),
]

FUNKCJE_AUTORA = [
    ("adiunkt dr hab.", "assistant professor, PhD, DSc", "asst. prof., PhD, DSc"),
    ("asystent dr", "assistant, PhD", "asst., PhD"),
    ("bibliotekarz", "librarian", "librarian"),
    ("doktorant", "doctoral student", "PhD student"),
    ("dydaktyk kliniczny", "clinical teacher", "clin. teach."),
    ("dyrektor", "director", "director"),
    ("dyrektor Biblioteki Głównej", "Director of the Main Library", "Dir. ML"),
    ("dziekan", "dean", "dean"),
    ("instruktor", "instructor", "instructor"),
    ("kerownik działu", "head of department", "head of dept."),
    ("kierownik działu", "head of department", "head of dept."),
    ("kierownik dziekanatu", "head of the dean's office", "head of dean's off."),
    ("kustosz", "curator", "curator"),
    ("lekarz-rezyden", "resident physician", "resident"),
    ("lekarz-rezydent", "resident physician", "resident"),
    ("lektor", "language instructor", "lang. instr."),
    ("lektor dr", "language instructor, PhD", "lang. instr., PhD"),
    ("młodszy asystent dr", "junior assistant, PhD", "jr. asst., PhD"),
    ("młodszy specjalista", "junior specialist", "jr. spec."),
    (
        "młodszy specjalista badawczo-techniczny",
        "junior research and technical specialist",
        "jr. R&T spec.",
    ),
    (
        "młodszy specjalista techniczny",
        "junior technical specialist",
        "jr. tech. spec.",
    ),
    ("p.o. zastępcy kierownika", "acting deputy head", "act. dep. head"),
    ("post-doc", "postdoc", "postdoc"),
    ("prodziekan", "vice-dean", "vice-dean"),
    ("profesor", "professor", "prof."),
    ("profesor instytutu", "institute professor", "inst. prof."),
    (
        "profesor / sekretarz naukowy / zastępca dyrektora ds. naukowych",
        "professor / scientific secretary / deputy director for research",
        "prof. / sci. secr. / dep. dir. for research",
    ),
    ("profesor uczelni", "university professor", "univ. prof."),
    ("profesor zwyczajny", "full professor", "full prof."),
    ("prorektor", "vice-rector", "vice-rector"),
    ("referent", "administrative officer", "admin. off."),
    ("rektor-komendant", "Rector-Commandant", "Rector-Commandant"),
    ("samodzielny specjalista", "senior specialist", "sr. spec."),
    (
        "samodzielny specjalista techniczny",
        "senior technical specialist",
        "sr. tech. spec.",
    ),
    ("specjalista", "specialist", "spec."),
    (
        "specjalista badawczo-techniczny",
        "research and technical specialist",
        "R&T spec.",
    ),
    ("specjalista techniczny", "technical specialist", "tech. spec."),
    ("starszy bibliotekarz", "senior librarian", "sr. librarian"),
    ("starszy wykładowca", "senior lecturer", "sr. lect."),
    ("student", "student", "student"),
    ("technik", "technician", "tech."),
    ("wykładowca", "lecturer", "lect."),
    ("zastępca dyrektora", "deputy director", "dep. dir."),
    (
        "zastępca dyrektora Biblioteki Głównej",
        "Deputy Director of the Main Library",
        "Dep. Dir. ML",
    ),
]

#: „Obca jednostka”, „Obca Jednostka UAFM”, „Obca jednostka - MWSL”…
OBCA_JEDNOSTKA = re.compile(r"^\s*obca\s+jednostka\b(?P<reszta>.*)$", re.IGNORECASE)


def nazwa_obcej_jednostki_en(nazwa):
    """„Obca jednostka UAFM” → „External unit UAFM”; inne nazwy → ``None``."""
    m = OBCA_JEDNOSTKA.match(nazwa or "")
    if m is None:
        return None
    return ("External unit" + m.group("reszta").rstrip()).strip()


def wypelnij_obce_jednostki(model):
    zmienione = 0
    for obj in model.objects.filter(nazwa__iregex=r"^\s*obca\s+jednostka"):
        nazwa_en = nazwa_obcej_jednostki_en(obj.nazwa)
        if nazwa_en and _ustaw_puste(obj, {"nazwa_en": nazwa_en}):
            zmienione += 1
    return zmienione


def wypelnij(apps):
    m = lambda nazwa: apps.get_model("bpp", nazwa)  # noqa: E731
    return {
        "Typ_Odpowiedzialnosci": wypelnij_wg_nazwy(
            m("Typ_Odpowiedzialnosci"), TYPY_ODPOWIEDZIALNOSCI
        ),
        "Funkcja_Autora": wypelnij_wg_nazwy(m("Funkcja_Autora"), FUNKCJE_AUTORA),
        "Jednostka": wypelnij_obce_jednostki(m("Jednostka")),
    }


def naprzod(apps, schema_editor):
    wypelnij(apps)


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0586_wersja_angielska_slowniki_dane"),
    ]

    operations = [
        migrations.RunPython(naprzod, migrations.RunPython.noop),
    ]
