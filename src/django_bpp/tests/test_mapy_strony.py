"""Mapa strony osobna dla każdej uczelni serwera wielouczelnianego."""

import gzip

import pytest
from django.contrib.sites.models import Site
from django.core.management import CommandError, call_command
from model_bakery import baker

from bpp.models import (
    Autor,
    Autor_Jednostka,
    Praca_Doktorska,
    Status_Korekty,
    Typ_Odpowiedzialnosci,
    Ukryj_Status_Korekty,
    Wydawnictwo_Ciagle,
)

HOST1 = "uczelnia1.localhost"
HOST2 = "uczelnia2.localhost"


@pytest.fixture
def static_root(settings, tmp_path):
    settings.STATIC_ROOT = str(tmp_path)
    settings.ALLOWED_HOSTS = ["*"]
    Site.objects.clear_cache()
    yield tmp_path
    Site.objects.clear_cache()


def _publikacja(tytul, *jednostki, **kwargs):
    praca = baker.make(Wydawnictwo_Ciagle, tytul_oryginalny=tytul, **kwargs)
    typ, _ = Typ_Odpowiedzialnosci.objects.get_or_create(skrot="aut.", nazwa="autor")
    for n, jednostka in enumerate(jednostki):
        baker.make(
            "bpp.Wydawnictwo_Ciagle_Autor",
            rekord=praca,
            autor=baker.make(Autor, nazwisko="Zet"),
            jednostka=jednostka,
            typ_odpowiedzialnosci=typ,
            zapisany_jako=f"Zet {n}",
            kolejnosc=n,
        )
    return praca


def _tresc(static_root, uczelnia):
    return "".join(
        p.read_text() for p in static_root.glob(f"sitemap-u{uczelnia.pk}-*.xml")
    )


@pytest.mark.django_db
def test_kazda_uczelnia_ma_wlasna_mape(
    client, static_root, uczelnia1, uczelnia2, jednostka_uczelnia1, jednostka_uczelnia2
):
    (static_root / "sitemap.xml").write_text("dawna wspólna mapa")
    (static_root / "sitemap-autor-a-1.xml.gz").write_text("dawna wspólna mapa")
    (static_root / "robots.txt").write_text("nie ruszać")

    autorzy = []
    for nazwisko, jednostka in [
        ("Aaa", jednostka_uczelnia1),
        ("Abb", jednostka_uczelnia2),
    ]:
        autor = baker.make(Autor, nazwisko=nazwisko)
        Autor_Jednostka.objects.create(autor=autor, jednostka=jednostka)
        autorzy.append(autor)

    tylko1 = _publikacja("A pierwsza", jednostka_uczelnia1)
    tylko2 = _publikacja("A druga", jednostka_uczelnia2)
    wspolna = _publikacja("A wspólna", jednostka_uczelnia1, jednostka_uczelnia2)
    doktorat = baker.make(
        Praca_Doktorska, tytul_oryginalny="A doktorat", jednostka=jednostka_uczelnia1
    )

    call_command("refresh_sitemap", verbosity=0)

    mapa1 = _tresc(static_root, uczelnia1)
    mapa2 = _tresc(static_root, uczelnia2)
    assert HOST2 not in mapa1
    assert HOST1 not in mapa2

    def loc(host, sciezka):
        return f"<loc>https://{host}{sciezka}</loc>"

    for host, mapa, swoje, cudze in [
        (HOST1, mapa1, [tylko1, wspolna, doktorat], [tylko2]),
        (HOST2, mapa2, [tylko2, wspolna], [tylko1, doktorat]),
    ]:
        assert loc(host, "/") in mapa
        for praca in swoje:
            assert loc(host, praca.get_absolute_url()) in mapa
        for praca in cudze:
            assert loc(host, praca.get_absolute_url()) not in mapa

    assert autorzy[0].slug in mapa1 and autorzy[0].slug not in mapa2
    assert autorzy[1].slug in mapa2 and autorzy[1].slug not in mapa1
    assert jednostka_uczelnia1.slug in mapa1 and jednostka_uczelnia1.slug not in mapa2
    assert jednostka_uczelnia2.slug in mapa2 and jednostka_uczelnia2.slug not in mapa1

    # /sitemap.xml: indeks według hosta, a pliki z indeksu istnieją
    for host, uczelnia in [(HOST1, uczelnia1), (HOST2, uczelnia2)]:
        res = client.get("/sitemap.xml", HTTP_HOST=host)
        assert res.status_code == 200
        indeks = res.content.decode()
        plik = f"sitemap-u{uczelnia.pk}-autor-a-1.xml"
        assert f"<loc>https://{host}/static/{plik}.gz</loc>" in indeks
        assert indeks.count("<loc>") == indeks.count(f"<loc>https://{host}/static/")
        assert (
            gzip.decompress((static_root / f"{plik}.gz").read_bytes())
            == (static_root / plik).read_bytes()
        )

    # Dawna mapa wspólna znika, obce pliki zostają
    assert not (static_root / "sitemap.xml").exists()
    assert not (static_root / "sitemap-autor-a-1.xml.gz").exists()
    assert (static_root / "robots.txt").read_text() == "nie ruszać"


@pytest.mark.django_db
def test_ukryte_statusy_liczone_dla_danej_uczelni(
    static_root, uczelnia1, uczelnia2, jednostka_uczelnia1, jednostka_uczelnia2
):
    status = baker.make(Status_Korekty, nazwa="ukryty w pierwszej")
    Ukryj_Status_Korekty.objects.create(
        uczelnia=uczelnia1, status_korekty=status, podglad=True
    )
    praca = _publikacja(
        "A z ukrytym statusem",
        jednostka_uczelnia1,
        jednostka_uczelnia2,
        status_korekty=status,
    )

    call_command("refresh_sitemap", verbosity=0)

    assert praca.get_absolute_url() not in _tresc(static_root, uczelnia1)
    assert praca.get_absolute_url() in _tresc(static_root, uczelnia2)


@pytest.mark.django_db
def test_znikaja_pliki_usunietej_uczelni(static_root, uczelnia1, uczelnia2):
    call_command("refresh_sitemap", verbosity=0)
    pk2 = uczelnia2.pk
    assert list(static_root.glob(f"sitemap-u{pk2}*"))

    uczelnia2.delete()
    call_command("refresh_sitemap", verbosity=0)

    for uczelnia_pk in (uczelnia1.pk, pk2):
        assert not list(static_root.glob(f"sitemap-u{uczelnia_pk}*"))
    assert (static_root / "sitemap.xml").exists()


def test_wylaczone_mapy_daja_czytelny_blad(settings):
    settings.ENABLE_SITEMAPS = False
    with pytest.raises(CommandError, match="wyłączone"):
        call_command("refresh_sitemap", verbosity=0)
