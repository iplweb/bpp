import gzip
import os
from pathlib import Path

import pytest
from django.contrib.sites.models import Site
from django.core.management import call_command
from model_bakery import baker

from bpp.models.autor import Autor
from bpp.models.patent import Patent
from bpp.models.praca_doktorska import Praca_Doktorska
from bpp.models.praca_habilitacyjna import Praca_Habilitacyjna
from bpp.models.struktura import Jednostka, Uczelnia
from bpp.models.wydawnictwo_ciagle import Wydawnictwo_Ciagle
from bpp.models.wydawnictwo_zwarte import Wydawnictwo_Zwarte

SEKCJE = [
    "jednostka",
    "uczelnia",
    "autor-a",
    "wydawnictwo-ciagle-a",
    "wydawnictwo-zwarte-a",
    "praca-doktorska-a",
    "praca-habilitacyjna-a",
    "patent-a",
]


@pytest.fixture
def static_root(settings, tmp_path) -> Path:
    """STATIC_ROOT poza katalogiem bieżącym i poza MEDIA_ROOT, jak na produkcji
    (wolumen ``/staticroot``, proces w ``/app``)."""
    katalog = tmp_path / "staticroot"
    katalog.mkdir()
    settings.STATIC_ROOT = str(katalog)
    assert os.path.relpath(katalog).startswith("..")
    return katalog


@pytest.fixture
def dane_sitemap(db):
    Site.objects.update_or_create(
        pk=1, defaults={"domain": "bpp.example.com", "name": "bpp"}
    )
    Site.objects.clear_cache()
    # Jedna uczelnia na serwerze; kilka: django_bpp/tests/test_mapy_strony.py
    uczelnia = baker.make(Uczelnia, site_id=1)
    jednostka = baker.make(Jednostka, parent=None, uczelnia=uczelnia)
    baker.make(Autor, nazwisko="Alan", aktualna_jednostka=jednostka)
    baker.make(Wydawnictwo_Ciagle, tytul_oryginalny="A case of")
    baker.make(Wydawnictwo_Zwarte, tytul_oryginalny="A case of")
    baker.make(Praca_Doktorska, tytul_oryginalny="A case of", jednostka=jednostka)
    baker.make(Praca_Habilitacyjna, tytul_oryginalny="A case of", jednostka=jednostka)
    baker.make(Patent, tytul_oryginalny="A case of")
    yield
    Site.objects.clear_cache()


@pytest.mark.parametrize("ukosnik", ["", "/"])
def test_refresh_sitemap_zapisuje_w_static_root(
    client, settings, static_root, dane_sitemap, ukosnik
):
    # bpp-deploy ustawia STATIC_ROOT=/staticroot/ (z ukośnikiem na końcu)
    settings.STATIC_ROOT += ukosnik

    call_command("refresh_sitemap", verbosity=0)

    indeks = (static_root / "sitemap.xml").read_text()

    for sekcja in SEKCJE:
        nazwa = f"sitemap-{sekcja}-1.xml"
        tresc = (static_root / nazwa).read_bytes()
        assert b"<loc>https://bpp.example.com/" in tresc
        assert gzip.decompress((static_root / f"{nazwa}.gz").read_bytes()) == tresc
        assert f"<loc>https://bpp.example.com/static/{nazwa}.gz</loc>" in indeks

        # Ten sam plik podaje też widok Django
        assert client.get(f"/{nazwa}").content == tresc

    assert "http://bpp.example.com" not in indeks

    # robots.txt wskazuje /sitemap.xml — musi to być świeżo zapisany indeks
    res = client.get("/sitemap.xml")
    assert res.status_code == 200
    assert res.content.decode() == indeks


def test_refresh_sitemap_nadpisuje_poprzednie_pliki(client, static_root, dane_sitemap):
    """Zaległe pliki z dawnego przebiegu mają zostać zastąpione, a nie
    zostać obok nowych pod nazwami typu ``sitemap_abc1234.xml``."""
    for nazwa in ["sitemap.xml", "sitemap-autor-a-1.xml", "sitemap-autor-a-1.xml.gz"]:
        (static_root / nazwa).write_text("STARY PLIK")

    call_command("refresh_sitemap", verbosity=0)
    pliki = sorted(p.relative_to(static_root) for p in static_root.rglob("*"))

    assert client.get("/sitemap.xml").content != b"STARY PLIK"
    autorzy = (static_root / "sitemap-autor-a-1.xml").read_bytes()
    assert b"<loc>https://bpp.example.com/" in autorzy
    assert (
        gzip.decompress((static_root / "sitemap-autor-a-1.xml.gz").read_bytes())
        == autorzy
    )

    Autor.objects.filter(nazwisko="Alan").update(slug="zmieniony-slug")
    call_command("refresh_sitemap", verbosity=0)

    assert sorted(p.relative_to(static_root) for p in static_root.rglob("*")) == pliki
    assert "zmieniony-slug" in (static_root / "sitemap-autor-a-1.xml").read_text()
