"""Strony odwiedzane z „trującymi” danymi — lista jako dane.

Nową stronę dopisuje się jedną linią ``Strona(...)``. ``url`` dostaje
``TrujaceDane`` i zwraca ścieżkę. ``rola``: ``anon`` (bez logowania) albo
``admin``. ``fikstury``: dodatkowe fikstury z danymi potrzebne stronie.
``xfail`` / ``xfail_serwer``: strona z wykonaniem ładunku (w przeglądarce /
w HTML-u z serwera), którego poprawka jest w toku (``strict=True`` — po
poprawce trzeba zdjąć oznaczenie).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import quote

import pytest
from django.urls import reverse

from integration_tests.xss.ladunki import PREFIKS, ladunek


@dataclass(frozen=True)
class Strona:
    nazwa: str
    url: Callable
    rola: str = "anon"
    fikstury: tuple[str, ...] = ()
    xfail: str | None = None
    # To samo dla warstwy bez przeglądarki (HTML z serwera).
    xfail_serwer: str | None = None


def _praca(rekord):
    return lambda d: reverse(
        "bpp:browse_praca",
        args=(type(getattr(d, rekord))._meta.model_name, getattr(d, rekord).pk),
    )


def _admin(model, akcja="changelist", obiekt=None, zapytanie=""):
    def url(d):
        app = "bpp"
        if akcja == "changelist":
            return reverse(f"admin:{app}_{model}_changelist") + zapytanie
        return reverse(f"admin:{app}_{model}_{akcja}", args=(getattr(d, obiekt).pk,))

    return url


SZUKAJ = "?q=" + PREFIKS
# Bez ``page``: nienumeryczny ``page`` odrzuca middleware (HTTP 444).
ODBITY = "?q=" + quote(ladunek(99)) + "&search=" + quote(ladunek(98))

STRONY_PUBLICZNE = [
    Strona("strona główna", lambda d: "/"),
    Strona("strona główna z odbitym ?q", lambda d: "/" + ODBITY),
    Strona("uczelnia", lambda d: d.uczelnia.get_absolute_url()),
    Strona("lista wydziałów", lambda d: reverse("bpp:browse_wydzialy")),
    Strona("wydział", lambda d: d.wydzial.get_absolute_url()),
    Strona("lista jednostek", lambda d: reverse("bpp:browse_jednostki")),
    Strona(
        "lista jednostek z wyszukiwaniem",
        lambda d: reverse("bpp:browse_jednostki") + "?search=" + PREFIKS,
    ),
    Strona("jednostka", lambda d: d.jednostka.get_absolute_url()),
    Strona("lista autorów", lambda d: reverse("bpp:browse_autorzy")),
    Strona(
        "lista autorów z wyszukiwaniem",
        lambda d: reverse("bpp:browse_autorzy") + "?search=" + PREFIKS,
    ),
    Strona(
        "lista autorów z odbitym wyszukiwaniem",
        lambda d: reverse("bpp:browse_autorzy") + "?search=" + quote(ladunek(97)),
    ),
    Strona("autor", lambda d: d.autor.get_absolute_url()),
    Strona(
        "autor — stopnie naukowe",
        lambda d: d.autor.get_absolute_url(),
        fikstury=("trujacy_doktorat",),
    ),
    Strona(
        "autor — powiązania",
        lambda d: reverse("bpp:browse_autor_powiazania", args=(d.autor.pk,)),
    ),
    Strona("lista źródeł", lambda d: reverse("bpp:browse_zrodla")),
    Strona("źródło", lambda d: d.zrodlo.get_absolute_url()),
    Strona("lista wydawców", lambda d: reverse("bpp:browse_wydawcy")),
    Strona("wydawca", lambda d: d.wydawca.get_absolute_url()),
    Strona("rok", lambda d: reverse("bpp:browse_rok", args=(d.ciagle.rok,))),
    Strona("praca — artykuł", _praca("ciagle")),
    Strona("praca — książka", _praca("zwarte")),
    Strona(
        "ranking autorów",
        lambda d: reverse("bpp:ranking-autorow", args=(d.ciagle.rok, d.ciagle.rok)),
    ),
    Strona("logowanie", lambda d: reverse("login_form")),
    Strona(
        "raport autorów — formularz",
        lambda d: (
            reverse("nowe_raporty:raport_form", args=("raport-autorow",))
            + f"?obiekt={d.autor.pk}"
        ),
        fikstury=("raporty_domyslne",),
    ),
    Strona(
        "raport autorów — wynik",
        lambda d: reverse(
            "nowe_raporty:raport_generuj",
            args=("raport-autorow", d.autor.pk, d.ciagle.rok, d.ciagle.rok),
        ),
        fikstury=("raporty_domyslne",),
    ),
    Strona("wyszukiwarka", lambda d: reverse("multiseek:index")),
    Strona("wyszukiwarka — wyniki", lambda d: reverse("multiseek:results")),
    Strona("wyszukiwarka — podgląd wyników", lambda d: reverse("live-results")),
    Strona("wyszukiwarka z odbitym ?q", lambda d: reverse("multiseek:index") + ODBITY),
]

STRONY_ADMINA = [
    Strona("admin — pulpit", lambda d: reverse("admin:index"), "admin"),
    Strona("admin — autorzy", _admin("autor", zapytanie=SZUKAJ), "admin"),
    Strona("admin — autorzy z odbitym ?q", _admin("autor", zapytanie=ODBITY), "admin"),
    Strona("admin — autor", _admin("autor", "change", "autor"), "admin"),
    Strona("admin — jednostki", _admin("jednostka", zapytanie=SZUKAJ), "admin"),
    Strona("admin — jednostka", _admin("jednostka", "change", "jednostka"), "admin"),
    Strona("admin — uczelnia", _admin("uczelnia", "change", "uczelnia"), "admin"),
    Strona("admin — źródła", _admin("zrodlo", zapytanie=SZUKAJ), "admin"),
    Strona("admin — źródło", _admin("zrodlo", "change", "zrodlo"), "admin"),
    Strona("admin — wydawcy", _admin("wydawca", zapytanie=SZUKAJ), "admin"),
    Strona(
        "admin — prace ciągłe", _admin("wydawnictwo_ciagle", zapytanie=SZUKAJ), "admin"
    ),
    Strona(
        "admin — praca ciągła",
        _admin("wydawnictwo_ciagle", "change", "ciagle"),
        "admin",
    ),
    Strona(
        "admin — prace zwarte", _admin("wydawnictwo_zwarte", zapytanie=SZUKAJ), "admin"
    ),
    Strona(
        "admin — praca zwarta",
        _admin("wydawnictwo_zwarte", "change", "zwarte"),
        "admin",
    ),
    Strona("admin — konferencje", _admin("konferencja"), "admin"),
    Strona("admin — serie wydawnicze", _admin("seria_wydawnicza"), "admin"),
    Strona("admin — dyscypliny", _admin("dyscyplina_naukowa"), "admin"),
    Strona("admin — historia autora", _admin("autor", "history", "autor"), "admin"),
    Strona("admin — usuwanie autora", _admin("autor", "delete", "autor"), "admin"),
    Strona(
        "deduplikator autorów",
        lambda d: reverse("deduplikator_autorow:duplicate_authors"),
        "admin",
        fikstury=("trujacy_kandydat_duplikatu",),
    ),
    Strona(
        "import list ministerialnych — wiersz",
        lambda d: reverse(
            "import_list_ministerialnych:importrow-detail",
            args=(
                d.wiersz_listy_ministerialnej.parent.pk,
                d.wiersz_listy_ministerialnej.pk,
            ),
        ),
        "admin",
        fikstury=("trujacy_wiersz_listy_ministerialnej",),
    ),
    Strona(
        "liczba N — udziały za cały okres",
        lambda d: reverse("ewaluacja_liczba_n:udzialy-za-calosc-list"),
        "admin",
        fikstury=("trujace_udzialy_liczby_n",),
    ),
]


#: Powód ``xfail_serwer`` stron modułów, które mają jeszcze skrypty inline.
SKRYPTY_INLINE = "skrypty inline w szablonie — do przeniesienia do pliku .js"


def _modul(nazwa_url, xfail_serwer=None):
    """Strona modułu dla zalogowanych (poza panelem admina): nazwa = URL."""
    return Strona(
        nazwa_url, lambda d: reverse(nazwa_url), "admin", xfail_serwer=xfail_serwer
    )


#: Strony modułów dla zalogowanych spoza ``/admin/`` — tylko do testu CSP
#: (``test_csp_bez_inline.py``), bez ładunków XSS. Strona, która ma jeszcze
#: skrypty inline, dostaje ``xfail_serwer`` (``strict=True``): po
#: przeniesieniu skryptów do plików test każe zdjąć oznaczenie, więc lista
#: znanych naruszeń może się tylko kurczyć.
STRONY_ZALOGOWANE = [
    _modul("bpp:profil-uzytkownika"),
    _modul("bpp:profil-edycja"),
    _modul("bpp:profil-wybrane-publikacje"),
    _modul("bpp:ranking_autorow_formularz"),
    _modul("bpp:zapytanie", SKRYPTY_INLINE),
    _modul("deduplikator_autorow:duplicate_authors", SKRYPTY_INLINE),
    _modul("ewaluacja_dwudyscyplinowcy:index"),
    _modul("ewaluacja_liczba_n:index", SKRYPTY_INLINE),
    _modul("ewaluacja_liczba_n:autorzy-list", SKRYPTY_INLINE),
    _modul("ewaluacja_liczba_n:udzialy-za-calosc-list", SKRYPTY_INLINE),
    _modul("ewaluacja_liczba_n:weryfikuj-baze"),
    _modul("ewaluacja_metryki:lista", SKRYPTY_INLINE),
    _modul("ewaluacja_metryki:metryki_jednostek"),
    _modul("ewaluacja_metryki:statystyki", SKRYPTY_INLINE),
    _modul("ewaluacja_metryki:metryki_wydzialow"),
    _modul("ewaluacja_optymalizacja:index"),
    _modul("ewaluacja_optymalizacja:run-list"),
    _modul("ewaluacja_optymalizacja:capacity-analysis-list"),
    _modul("ewaluacja_optymalizacja:discipline-comparison"),
    _modul("ewaluacja_optymalizacja:database-verification"),
    _modul("ewaluacja_optymalizacja:discipline-swap-list"),
    _modul("ewaluacja_optymalizacja:unpinning-list"),
    _modul("ewaluacja_optymalizacja:evaluation-browser"),
    _modul("ewaluacja_optymalizuj_publikacje:index", SKRYPTY_INLINE),
    _modul("import_dyscyplin:index"),
    _modul("import_dyscyplin:create"),
    _modul("importer_autorow_pbn:main"),
    _modul("importer_publikacji:index", SKRYPTY_INLINE),
    _modul("importer_publikacji:sessions", SKRYPTY_INLINE),
    _modul("importer_publikacji:wiele-doi", SKRYPTY_INLINE),
    _modul("import_list_if:index"),
    _modul("import_list_if:new"),
    _modul("import_list_ministerialnych:index"),
    _modul("import_list_ministerialnych:utworz-import"),
    _modul("import_polon:index"),
    _modul("import_polon:utworz-import"),
    _modul("import_polon:index-absencji"),
    _modul("import_polon:utworz-import-absencji"),
    _modul("import_pracownikow:index", SKRYPTY_INLINE),
    _modul("import_pracownikow:new", SKRYPTY_INLINE),
    _modul("import_punktacji_zrodel:index"),
    _modul("import_punktacji_zrodel:new"),
    _modul("komparator_pbn:main"),
    _modul("komparator_pbn_udzialy:list"),
    _modul("komparator_publikacji_pbn:comparison_list", SKRYPTY_INLINE),
    _modul("pbn_komparator_zrodel:list"),
    _modul("pbn_komparator_zrodel:dyscypliny_list"),
    _modul("nowe_raporty:index"),
    _modul("oswiadczenia:wydruk"),
    _modul("pbn_downloader_app:main", SKRYPTY_INLINE),
    _modul("pbn_import:dashboard", SKRYPTY_INLINE),
    _modul("pbn_export_queue:export-queue-list", SKRYPTY_INLINE),
    _modul("pbn_wysylka_oswiadczen:main", SKRYPTY_INLINE),
    _modul("przemapuj_prace_autora:wybierz_autora"),
    _modul("przemapuj_zrodla_pbn:lista_skasowanych_zrodel"),
    _modul("raport_slotow:index-upowaznienia"),
    _modul("raport_slotow:index", SKRYPTY_INLINE),
    _modul("raport_slotow:index-ewaluacja"),
    _modul("raport_slotow:lista-raport-slotow-uczelnia"),
    _modul("raport_slotow:utworz-raport-slotow-uczelnia"),
    _modul("raport_slotow:raport-slotow-zerowy-parametry"),
    _modul("deduplikator_publikacji:duplicate_publications"),
    _modul("deduplikator_zrodel:duplicate_sources"),
]

STRONY = STRONY_PUBLICZNE + STRONY_ADMINA


def _id(tekst):
    ascii_ = unicodedata.normalize("NFKD", tekst).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_.lower()).strip("-")


def parametry(strony, serwer=False):
    """Parametry pytest: czytelne id i ``xfail`` właściwy dla warstwy."""
    wynik = []
    for s in strony:
        powod = s.xfail_serwer if serwer else s.xfail
        znaczniki = [pytest.mark.xfail(strict=True, reason=powod)] if powod else []
        wynik.append(pytest.param(s, id=_id(s.nazwa), marks=znaczniki))
    return wynik
