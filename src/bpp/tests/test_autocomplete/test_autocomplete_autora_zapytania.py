"""Autocomplete autora: wyniki i kolejność jak przed optymalizacją zapytania.

Widoki autocomplete autora liczyły grupę „nasza uczelnia / historycznie /
zewnętrzni” przez ``EXISTS`` po ``bpp_autor_jednostka`` (PostgreSQL czytał
i haszował całą tabelę przy każdym zapytaniu), dokładały niepotrzebny ranking
z ``GROUP BY``, a publiczne warianty zawężały wyniki JOIN-em z ``DISTINCT``
(``AutorQuerySet.kiedykolwiek_zwiazani``). Testy porównują nowe zapytania
z wzorcem zbudowanym po staremu — wyniki i kolejność mają być identyczne.
"""

import pytest
from django.db import connection
from django.db.models import Case, Exists, IntegerField, OuterRef, Value, When
from django.test.utils import CaptureQueriesContext
from model_bakery import baker

from bpp.models import Jednostka
from bpp.models.autor import Autor, Autor_Jednostka
from bpp.views.autocomplete.authors import (
    AutorAutocomplete,
    AutorAutocompleteBase,
    ImportAutorAutocomplete,
    PublicAutorAutocomplete,
    WyszukiwarkaAutorAutocomplete,
)
from fixtures.conftest_multisite import make_request_for_site

ZAPYTANIA = ["", "kow", "kowalski", "kowalski jan", "nowak", "an", "-", "zzz"]


def _wzorzec(q, uczelnia, tylko_zwiazani=False):
    """Zapytanie zbudowane tak jak przed optymalizacją (+ ``pk`` na końcu
    sortowania — wcześniej kolejność remisów była nieokreślona)."""
    qs = Autor.objects.fulltext_filter(q) if q else Autor.objects.all()
    qs = qs.annotate(
        grupa=Case(
            When(
                aktualna_jednostka__uczelnia=uczelnia,
                then=Value(AutorAutocompleteBase.GROUP_NASZA_UCZELNIA),
            ),
            When(
                Exists(
                    Autor_Jednostka.objects.filter(
                        autor=OuterRef("pk"), jednostka__uczelnia=uczelnia
                    )
                ),
                then=Value(AutorAutocompleteBase.GROUP_HISTORYCZNIE),
            ),
            default=Value(AutorAutocompleteBase.GROUP_ZEWNETRZNI),
            output_field=IntegerField(),
        )
    ).order_by("grupa", "nazwisko", "imiona", "pk")
    if tylko_zwiazani:
        qs = qs.kiedykolwiek_zwiazani(uczelnia)
    return list(qs.values_list("pk", "grupa"))


def _widok(klasa, site, q, user=None):
    view = klasa()
    view.request = make_request_for_site(site, user=user)
    view.q = q
    view.forwarded = {}
    return view


@pytest.fixture
def autorzy_w_grupach(uczelnia1, uczelnia2, jednostka_uczelnia1, jednostka_uczelnia2):
    """Autorzy we wszystkich trzech grupach, z remisami nazwisk i imion
    oraz z wieloma przypisaniami do jednostek tej samej uczelni."""
    druga_u1 = Jednostka.objects.create(
        uczelnia=uczelnia1,
        parent=jednostka_uczelnia1.parent,
        skrot="J2-U1",
        nazwa="Jednostka Druga U1",
    )

    def autor(nazwisko, imiona, *przypisania):
        a = baker.make(Autor, nazwisko=nazwisko, imiona=imiona)
        for jednostka, od, do in przypisania:
            baker.make(
                Autor_Jednostka,
                autor=a,
                jednostka=jednostka,
                rozpoczal_prace=od,
                zakonczyl_prace=do,
            )
        return a

    import datetime

    dawno = datetime.date(2001, 1, 1), datetime.date(2005, 1, 1)
    potem = datetime.date(2006, 1, 1), datetime.date(2010, 1, 1)
    teraz = datetime.date(2011, 1, 1), None

    # Obecni pracownicy U1 — w tym dwóch identycznych Janów Kowalskich.
    autor("Kowalski", "Jan", (jednostka_uczelnia1, *teraz))
    autor("Kowalski", "Jan", (druga_u1, *teraz))
    autor("Nowak", "Anna", (jednostka_uczelnia1, *dawno), (druga_u1, *teraz))
    # Historycznie w U1, teraz w U2 (kilka wpisów w U1 — bez duplikatów).
    autor(
        "Kowalski",
        "Jan",
        (jednostka_uczelnia1, *dawno),
        (druga_u1, *potem),
        (jednostka_uczelnia2, *teraz),
    )
    autor("Kowalska", "Anna", (jednostka_uczelnia1, *dawno))
    # Tylko U2 i bez żadnej jednostki — zewnętrzni dla U1.
    autor("Kowalski", "Jan", (jednostka_uczelnia2, *teraz))
    autor("Kowalewski", "Andrzej")
    autor("Nowak", "Jan")

    grupy = {
        grupa
        for q in ZAPYTANIA
        for _, grupa in _wzorzec(q, uczelnia1)
    }
    assert grupy == {1, 2, 3}, "dane testowe mają pokrywać wszystkie grupy"


@pytest.mark.django_db
@pytest.mark.parametrize("q", ZAPYTANIA)
def test_autor_autocomplete_wyniki_jak_przed_optymalizacja(
    q, autorzy_w_grupach, uczelnia1, site1, settings
):
    settings.ALLOWED_HOSTS = ["*"]
    qs = _widok(AutorAutocomplete, site1, q).get_queryset()
    assert list(qs.values_list("pk", "grupa_uczelnia")) == _wzorzec(q, uczelnia1)


@pytest.mark.django_db
@pytest.mark.parametrize("q", ZAPYTANIA)
@pytest.mark.parametrize(
    "klasa",
    [PublicAutorAutocomplete, WyszukiwarkaAutorAutocomplete, ImportAutorAutocomplete],
)
def test_publiczne_autocomplete_autora_wyniki_jak_przed_optymalizacja(
    klasa, q, autorzy_w_grupach, uczelnia1, site1, settings, admin_user
):
    """Warianty zawężone do autorów związanych z uczelnią (dawniej
    ``kiedykolwiek_zwiazani``: JOIN + ``DISTINCT``)."""
    settings.ALLOWED_HOSTS = ["*"]
    qs = _widok(klasa, site1, q, user=admin_user).get_queryset()
    assert list(qs.values_list("pk", "grupa_uczelnia")) == _wzorzec(
        q, uczelnia1, tylko_zwiazani=True
    )


@pytest.mark.django_db
@pytest.mark.parametrize("q", ["", "kowalski"])
@pytest.mark.parametrize(
    "klasa",
    [
        AutorAutocomplete,
        PublicAutorAutocomplete,
        WyszukiwarkaAutorAutocomplete,
        ImportAutorAutocomplete,
    ],
)
def test_autocomplete_autora_jedno_zapytanie_bez_rankingu_i_distinct(
    klasa, q, autorzy_w_grupach, site1, settings, admin_user
):
    """Strona podpowiedzi to jedno zapytanie, bez ``GROUP BY`` (ranking
    liczby autorstw) i bez ``DISTINCT`` (JOIN z historią zatrudnienia)."""
    settings.ALLOWED_HOSTS = ["*"]
    qs = _widok(klasa, site1, q, user=admin_user).get_queryset()

    with CaptureQueriesContext(connection) as ctx:
        wyniki = list(qs[:11])

    assert wyniki
    assert len(ctx.captured_queries) == 1
    sql = ctx.captured_queries[0]["sql"].upper()
    assert "GROUP BY" not in sql
    assert "DISTINCT" not in sql


@pytest.mark.django_db
def test_autocomplete_autora_zapytanie_przez_widok(
    autorzy_w_grupach, site1, settings, admin_client
):
    """Cały request: jedno zapytanie o autorów, reszta to sesja/użytkownik."""
    settings.ALLOWED_HOSTS = ["*"]
    admin_client.get("/bpp/autor-autocomplete/?q=kowalski", HTTP_HOST=site1.domain)

    with CaptureQueriesContext(connection) as ctx:
        res = admin_client.get(
            "/bpp/autor-autocomplete/?q=kowalski", HTTP_HOST=site1.domain
        )

    assert res.status_code == 200
    zapytania_o_autorow = [
        x["sql"] for x in ctx.captured_queries if 'FROM "bpp_autor"' in x["sql"]
    ]
    assert len(zapytania_o_autorow) == 1
