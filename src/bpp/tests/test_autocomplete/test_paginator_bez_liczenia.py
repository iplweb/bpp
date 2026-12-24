"""Pola autouzupełniania (select2) stronicują bez ``COUNT(*)``."""

import pytest
from dal.views import BaseQuerySetView
from django.core.paginator import EmptyPage, PageNotAnInteger
from django.db import connection
from django.test.utils import CaptureQueriesContext
from model_bakery import baker

from bpp.models import Jezyk
from bpp.paginator_autocomplete import PaginatorBezLiczenia


def test_paginator_podpiety_globalnie():
    assert BaseQuerySetView.paginator_class is PaginatorBezLiczenia


@pytest.mark.parametrize(
    "liczba,strona,oczekiwane,nastepna",
    [
        (25, 1, list(range(10)), True),
        (25, 2, list(range(10, 20)), True),
        (25, 3, list(range(20, 25)), False),
        (20, 2, list(range(10, 20)), False),
        (0, 1, [], False),
    ],
)
def test_strony_na_liscie(liczba, strona, oczekiwane, nastepna):
    p = PaginatorBezLiczenia(list(range(liczba)), 10)
    s = p.page(strona)
    assert list(s.object_list) == oczekiwane
    assert s.has_next() is nastepna
    assert s.has_previous() is (strona > 1)


def test_strona_poza_zakresem_i_bledny_numer():
    p = PaginatorBezLiczenia(list(range(5)), 10)
    with pytest.raises(EmptyPage):
        p.page(2)
    with pytest.raises(EmptyPage):
        p.page(0)
    with pytest.raises(PageNotAnInteger):
        p.page("abc")


@pytest.mark.django_db
def test_bez_count_w_sql():
    Jezyk.objects.all().delete()
    for i in range(12):
        baker.make(Jezyk, nazwa=f"język {i:02d}", skrot=f"j{i:02d}")

    with CaptureQueriesContext(connection) as ctx:
        s = PaginatorBezLiczenia(Jezyk.objects.order_by("nazwa"), 10).page(1)
        assert len(s.object_list) == 10
        assert s.has_next()

    assert len(ctx) == 1
    assert "COUNT(" not in ctx.captured_queries[0]["sql"].upper()


@pytest.mark.django_db
def test_autocomplete_bez_count(admin_client):
    for i in range(12):
        baker.make("bpp.Zrodlo", nazwa=f"Źródło {i:02d}")

    with CaptureQueriesContext(connection) as ctx:
        odpowiedz = admin_client.get("/bpp/zrodlo-autocomplete/", {"q": ""})

    assert odpowiedz.status_code == 200
    dane = odpowiedz.json()
    assert len(dane["results"]) == 10
    assert dane["pagination"]["more"] is True
    liczenie_zrodel = [
        q["sql"]
        for q in ctx.captured_queries
        if "COUNT(" in q["sql"].upper() and "bpp_zrodlo" in q["sql"]
    ]
    assert not liczenie_zrodel
