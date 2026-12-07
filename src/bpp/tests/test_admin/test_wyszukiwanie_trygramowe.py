"""Wyszukiwanie ``?q=`` w adminie przez indeksy trygramowe.

Dwie rzeczy do pilnowania:

* wyniki są IDENTYCZNE jak w zwykłym wyszukiwaniu Django (porównujemy
  z tym samym adminem, w którym mixin oddaje sterowanie dalej);
* wyrażenie w zapytaniu zgadza się z wyrażeniem indeksu z migracji
  (inaczej PostgreSQL po cichu wraca do czytania całej tabeli).
"""

from unittest import mock

import pytest
from django.contrib import admin as dj_admin
from django.db import connection, transaction
from django.test import RequestFactory
from model_bakery import baker

from bpp.admin.helpers.wyszukiwanie import (
    KOLUMNY_INDEKSU_TRYGRAMOWEGO,
    WyszukiwanieTrygramoweMixin,
)
from bpp.models import (
    Autor,
    Jednostka,
    Konferencja,
    Wydawca,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Zwarte,
    Zrodlo,
)
from fixtures.conftest_publications import (
    _wydawnictwo_ciagle_maker,
    _zwarte_maker,
)

ZAPYTANIA = [
    "zzpierwsze",
    "ZZDRUGIE",
    "zzpierwsze zzdrugie",
    '"zzpierwsze zzdrugie"',
    "zzdrugie zzpierwsze",
    "zzpierwsze zzbrak",
    # Słowo krótsze niż trygram obok dłuższego (np. „covid 19”).
    "zzpierwsze 19",
    "zz zzdrugie",
    "zzkowal a",
    "zzczasopismo",
    "zzkonferencja",
    "zzwydawca",
    "zznadrzedne",
    "zzjednostka",
    "zzkowal",
    "100%",
    "a_b",
    "zz",
    "z",
    "1987",
    "-",
    "zzbrak",
]


def _request(admin_user, tekst):
    request = RequestFactory().get("/", {"q": tekst})
    request.user = admin_user
    return request


def _wyszukaj(model, admin_user, tekst, *, mixin=True):
    model_admin = dj_admin.site._registry[model]
    request = _request(admin_user, tekst)
    queryset = model._default_manager.all()
    if mixin:
        wynik, duplikaty = model_admin.get_search_results(request, queryset, tekst)
    else:
        # Ten sam admin (ten sam łańcuch mixinów), tylko bez naszego mixinu.
        def bez_mixinu(self, request, queryset, search_term):
            return super(WyszukiwanieTrygramoweMixin, self).get_search_results(
                request, queryset, search_term
            )

        with mock.patch.object(
            WyszukiwanieTrygramoweMixin, "get_search_results", bez_mixinu
        ):
            wynik, duplikaty = model_admin.get_search_results(request, queryset, tekst)
    if duplikaty:
        wynik = wynik.distinct()
    return list(wynik.order_by("pk").values_list("pk", flat=True))


def _porownaj(model, admin_user):
    for tekst in ZAPYTANIA:
        z_mixinem = _wyszukaj(model, admin_user, tekst)
        bez_mixinu = _wyszukaj(model, admin_user, tekst, mixin=False)
        assert z_mixinem == bez_mixinu, tekst


@pytest.fixture
def publikacje_ciagle(wydawnictwo_ciagle):
    zrodlo = baker.make(Zrodlo, nazwa="Zzczasopismo Testowe", skrot="Zzcz. T.")
    konferencja = baker.make(Konferencja, nazwa="Zzkonferencja 2001")
    wc = _wydawnictwo_ciagle_maker
    rekordy = [
        wc(tytul_oryginalny="Zzpierwsze i zzdrugie razem", rok=1987),
        wc(tytul_oryginalny="Tylko zzpierwsze"),
        wc(tytul_oryginalny="Inne", uwagi="ZZDRUGIE w uwagach"),
        wc(tytul_oryginalny="Inne", zrodlo=zrodlo),
        wc(tytul_oryginalny="Inne", konferencja=konferencja),
        wc(tytul_oryginalny="Inne", szczegoly="s. 100% a_b"),
        wc(tytul_oryginalny="Inne", szczegoly="s. 1000 axb"),
        wc(tytul_oryginalny="Inne", doi="10.1000/zzpierwsze"),
        wc(tytul_oryginalny="Inne", doi=None, liczba_znakow_wydawniczych=None),
    ]
    # Słowa kluczowe: dwa osobne (Django wymaga, by WSZYSTKIE słowa pasowały
    # do tego samego wiersza złączenia), jedno z obydwoma słowami, jedno
    # uzupełniające tytuł.
    rekordy[-1].slowa_kluczowe.add("zzpierwsze kluczowe", "zzdrugie kluczowe")
    rekordy[2].slowa_kluczowe.add("zzpierwsze i zzdrugie")
    rekordy[1].slowa_kluczowe.add("zzdrugie")
    usuniety = wc(tytul_oryginalny="Usunięty zzpierwsze")
    usuniety.delete()
    return rekordy


@pytest.mark.django_db
def test_wyniki_identyczne_wydawnictwo_ciagle(publikacje_ciagle, admin_user):
    _porownaj(Wydawnictwo_Ciagle, admin_user)
    # Dla pewności, że porównanie w ogóle coś sprawdza:
    assert len(_wyszukaj(Wydawnictwo_Ciagle, admin_user, "zzpierwsze")) >= 4
    assert _wyszukaj(Wydawnictwo_Ciagle, admin_user, "zzpierwsze zzdrugie")


@pytest.mark.django_db
def test_wyniki_identyczne_wydawnictwo_zwarte(wydawnictwo_zwarte, admin_user):
    wydawca = baker.make(Wydawca, nazwa="Zzwydawca Testowy")
    nadrzedne = _zwarte_maker(tytul_oryginalny="Zznadrzedne Dzieło")
    _zwarte_maker(tytul_oryginalny="Rozdział", wydawnictwo_nadrzedne=nadrzedne)
    _zwarte_maker(tytul_oryginalny="Inne", wydawca=wydawca)
    _zwarte_maker(tytul_oryginalny="Zzpierwsze zzdrugie", rok=1987)
    _zwarte_maker(tytul_oryginalny="Inne", redakcja="red. ZZPIERWSZE")
    _zwarte_maker(tytul_oryginalny="Inne", isbn="100%-a_b")
    _zwarte_maker(tytul_oryginalny="Inne").slowa_kluczowe.add("zzpierwsze", "zzdrugie")
    _porownaj(Wydawnictwo_Zwarte, admin_user)
    assert len(_wyszukaj(Wydawnictwo_Zwarte, admin_user, "zznadrzedne")) == 2


@pytest.mark.django_db
def test_wyniki_identyczne_autor(admin_user, uczelnia, wydzial):
    jednostka = baker.make(
        Jednostka, nazwa="Zzjednostka Testowa", uczelnia=uczelnia, parent=wydzial
    )
    baker.make(Autor, imiona="Jan", nazwisko="Zzkowalski", tytul=None)
    baker.make(Autor, imiona="Zzpierwsze", nazwisko="Nowak", tytul=None)
    baker.make(
        Autor,
        imiona="Anna",
        nazwisko="Inna",
        tytul=None,
        aktualna_jednostka=jednostka,
        email="a_b@example.com",
    )
    baker.make(
        Autor,
        imiona="Ewa",
        nazwisko="Zzdrugie",
        poprzednie_nazwiska="Zzkowal",
        tytul=None,
        system_kadrowy_id=1987,
    )
    _porownaj(Autor, admin_user)
    assert len(_wyszukaj(Autor, admin_user, "zzkowal")) == 2


def _plan(queryset):
    sql, params = queryset.query.sql_with_params()
    with transaction.atomic(), connection.cursor() as cursor:
        # Na małej bazie testowej planista wybrałby skan tabeli albo pełny
        # przegląd klucza głównego — wyłączamy je, żeby sprawdzić samą
        # możliwość użycia indeksu trygramowego.
        for ustawienie in (
            "enable_seqscan",
            "enable_indexscan",
            "enable_indexonlyscan",
        ):
            cursor.execute(f"SET LOCAL {ustawienie} = off")
        cursor.execute("EXPLAIN " + sql, params)
        return "\n".join(r[0] for r in cursor.fetchall())


@pytest.mark.django_db
@pytest.mark.parametrize(
    "model", [Wydawnictwo_Ciagle, Wydawnictwo_Zwarte, Autor], ids=str
)
@pytest.mark.parametrize("tekst", ["kowal", "12345"])
def test_zapytanie_uzywa_indeksu_z_migracji(model, tekst, admin_user):
    model_admin = dj_admin.site._registry[model]
    assert isinstance(model_admin, WyszukiwanieTrygramoweMixin)
    queryset, duplikaty = model_admin.get_search_results(
        _request(admin_user, tekst), model._default_manager.all(), tekst
    )
    assert not duplikaty
    assert f"{model._meta.db_table}_admin_szukaj_trgm" in _plan(queryset)


@pytest.mark.django_db
def test_indeks_zrodla_uzywany_przez_wyszukiwanie_publikacji(admin_user):
    model_admin = dj_admin.site._registry[Wydawnictwo_Ciagle]
    queryset, _ = model_admin.get_search_results(
        _request(admin_user, "kowal"),
        Wydawnictwo_Ciagle.objects.all(),
        "kowal",
    )
    assert "bpp_zrodlo_admin_szukaj_trgm" in _plan(queryset)


@pytest.mark.django_db
def test_kazda_tabela_ma_indeks():
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT indexname FROM pg_indexes WHERE indexname LIKE %s",
            ["%_admin_szukaj_trgm"],
        )
        indeksy = {r[0] for r in cursor.fetchall()}
    assert indeksy == {f"{t}_admin_szukaj_trgm" for t in KOLUMNY_INDEKSU_TRYGRAMOWEGO}
