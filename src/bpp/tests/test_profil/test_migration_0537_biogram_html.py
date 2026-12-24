"""Migracja 0537: biogramy w Markdownie → HTML."""

from importlib import import_module

import pytest
from django.apps import apps
from model_bakery import baker

from bpp.models import Autor

migracja = import_module("bpp.migrations.0537_biogram_tylko_html")

pytestmark = pytest.mark.django_db


def test_markdown_zamieniony_bez_zmiany_wygladu():
    autor = baker.make(Autor, biogram="**a** & b", biogram_format="md")
    Autor.objects.filter(pk=autor.pk).update(ostatnio_zmieniony="2020-01-01T00:00Z")
    autor.refresh_from_db()
    przed, data = autor.biogram_html, autor.ostatnio_zmieniony
    migracja.zamien_markdown_na_html(apps, None)
    autor.refresh_from_db()
    assert autor.biogram == "<p><strong>a</strong> &amp; b</p>"
    assert autor.biogram_format == "html"
    assert autor.biogram_html == przed
    assert autor.ostatnio_zmieniony == data


def test_html_i_puste_bez_zmian():
    html = baker.make(Autor, biogram="<p>**x**</p>", biogram_format="html")
    pusty = baker.make(Autor, biogram="", biogram_format="md")
    migracja.zamien_markdown_na_html(apps, None)
    html.refresh_from_db()
    pusty.refresh_from_db()
    assert html.biogram == "<p>**x**</p>"
    assert pusty.biogram == ""


def test_kosz_pominiety():
    autor = baker.make(Autor, biogram="**a**", biogram_format="md")
    autor.delete()
    migracja.zamien_markdown_na_html(apps, None)
    autor = Autor.global_objects.get(pk=autor.pk)
    assert (autor.biogram, autor.biogram_format) == ("**a**", "md")


def test_nowy_autor_ma_html():
    assert Autor().biogram_format == "html"
