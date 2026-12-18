"""FD 669: zakładka „EN” w panelu i angielskie wersje tekstów uczelni
i jednostki (dopełniacz, tytuł i komunikat strony głównej, opis jednostki).

Każde pole angielskie jest opcjonalne: puste = wersja polska.
"""

import re

import pytest
from django.conf import settings
from django.utils import translation

from bpp.models import Jednostka
from bpp.models.abstract.naming import forma_dzierzawcza


def _pobierz(client, url, jezyk):
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = jezyk
    odpowiedz = client.get(url, follow=True)
    assert odpowiedz.status_code == 200
    return odpowiedz.content.decode("utf-8")


def _zakladki(tresc):
    return re.findall(r'data-grp-tab="[^"]*">([^<]*)<', tresc)


# --- Model --------------------------------------------------------------------


@pytest.mark.parametrize(
    "nazwa,oczekiwana",
    [
        ("Medical Institute", "Medical Institute's"),
        ("University of Lodz", "University of Lodz's"),
        ("Academy of Arts", "Academy of Arts'"),
        ("Medical Institute's", "Medical Institute's"),
    ],
)
def test_forma_dzierzawcza(nazwa, oczekiwana):
    assert forma_dzierzawcza(nazwa) == oczekiwana


@pytest.mark.django_db
def test_dopelniacz_angielski_wpisany_ma_pierwszenstwo(uczelnia):
    uczelnia.nazwa_en = "Medical Institute"
    uczelnia.nazwa_dopelniacz_en = "the Medical Institute's"
    with translation.override("en"):
        assert uczelnia.nazwa_dopelniacz() == "the Medical Institute's"
    with translation.override("pl"):
        assert uczelnia.nazwa_dopelniacz() != "the Medical Institute's"


@pytest.mark.django_db
def test_tytul_i_komunikat_po_angielsku(uczelnia):
    uczelnia.tytul_strony_glownej = "Repozytorium FD669"
    uczelnia.tytul_strony_glownej_en = "Repository FD669"
    uczelnia.komunikat_strony_glownej = "<p>Komunikat FD669</p>"
    uczelnia.komunikat_strony_glownej_en = ""
    with translation.override("en"):
        assert uczelnia.tytul_strony_glownej_wyswietlany == "Repository FD669"
        # Bez komunikatu angielskiego — polski.
        assert uczelnia.komunikat_strony_glownej_wyswietlany == (
            "<p>Komunikat FD669</p>"
        )
        uczelnia.komunikat_strony_glownej_en = "<p>Notice FD669</p>"
        assert uczelnia.komunikat_strony_glownej_wyswietlany == (
            "<p>Notice FD669</p>"
        )
    with translation.override("pl"):
        assert uczelnia.tytul_strony_glownej_wyswietlany == "Repozytorium FD669"
        assert uczelnia.komunikat_strony_glownej_wyswietlany == (
            "<p>Komunikat FD669</p>"
        )


@pytest.mark.django_db
def test_pola_html_wersji_angielskiej_sanityzowane(uczelnia):
    uczelnia.tytul_strony_glownej_en = "<b>Title</b><script>zly()</script>"
    uczelnia.komunikat_strony_glownej_en = "<p>Notice</p><script>zly()</script>"
    uczelnia.save()
    uczelnia.refresh_from_db()
    assert "<script" not in uczelnia.tytul_strony_glownej_en
    assert "<script" not in uczelnia.komunikat_strony_glownej_en
    assert "<b>Title</b>" in uczelnia.tytul_strony_glownej_en


@pytest.fixture
def jednostka_z_opisem(uczelnia):
    return Jednostka.objects.create(
        nazwa="Katedra Opisów FD669",
        skrot="KOF669",
        uczelnia=uczelnia,
        aktualna=True,
        widoczna=True,
        pokazuj_opis=True,
        opis="<p>Opis polski FD669</p>",
        opis_en="<p>English description FD669</p><script>zly()</script>",
    )


@pytest.mark.django_db
def test_opis_jednostki_sanityzowany_i_wg_jezyka(jednostka_z_opisem):
    jednostka_z_opisem.refresh_from_db()
    assert "<script" not in jednostka_z_opisem.opis_en
    with translation.override("en"):
        assert "English description FD669" in jednostka_z_opisem.opis_wyswietlany
        jednostka_z_opisem.opis_en = ""
        assert "Opis polski FD669" in jednostka_z_opisem.opis_wyswietlany


# --- Strony publiczne ---------------------------------------------------------


@pytest.mark.django_db
def test_strona_glowna_po_angielsku(client, uczelnia):
    uczelnia.nazwa_en = "Medical Institute"
    uczelnia.tytul_strony_glownej_en = "Staff Bibliography FD669"
    uczelnia.komunikat_strony_glownej = "<p>Komunikat FD669</p>"
    uczelnia.komunikat_strony_glownej_en = "<p>Notice FD669</p>"
    uczelnia.save()

    tresc = _pobierz(client, "/", "en")
    assert "Medical Institute&#x27;s<br/>" in tresc
    assert "Staff Bibliography FD669" in tresc
    assert "Notice FD669" in tresc
    assert "Komunikat FD669" not in tresc
    assert 'alt="Medical Institute&#x27;s logo"' in tresc

    tresc_pl = _pobierz(client, "/", "pl")
    assert "Komunikat FD669" in tresc_pl
    assert "Notice FD669" not in tresc_pl
    assert "Staff Bibliography FD669" not in tresc_pl


@pytest.mark.django_db
def test_strona_jednostki_opis_po_angielsku(client, jednostka_z_opisem):
    url = jednostka_z_opisem.get_absolute_url()
    assert "English description FD669" in _pobierz(client, url, "en")
    tresc_pl = _pobierz(client, url, "pl")
    assert "Opis polski FD669" in tresc_pl
    assert "English description FD669" not in tresc_pl


# --- Panel --------------------------------------------------------------------


@pytest.mark.django_db
def test_uczelnia_zakladka_en_druga(admin_client, uczelnia):
    tresc = admin_client.get(f"/admin/bpp/uczelnia/{uczelnia.pk}/change/").content
    tresc = tresc.decode("utf-8")
    zakladki = _zakladki(tresc)
    assert zakladki[:2] == ["Ogólne", "EN"]
    for pole in (
        "nazwa_en",
        "nazwa_dopelniacz_en",
        "tytul_strony_glownej_en",
        "komunikat_strony_glownej_en",
    ):
        assert f'name="{pole}"' in tresc


@pytest.mark.django_db
@pytest.mark.parametrize(
    "url,pola",
    [
        ("/admin/bpp/jednostka/add/", ("nazwa_en", "opis_en")),
        ("/admin/bpp/charakter_formalny/add/", ("nazwa_en", "skrot_en")),
        ("/admin/bpp/typ_kbn/add/", ("nazwa_en", "skrot_en")),
        ("/admin/bpp/jezyk/add/", ("nazwa_en", "skrot_en")),
        ("/admin/bpp/tytul/add/", ("nazwa_en", "skrot_en_przed", "skrot_en_po")),
        ("/admin/bpp/funkcja_autora/add/", ("nazwa_en", "skrot_en")),
        ("/admin/bpp/typ_odpowiedzialnosci/add/", ("nazwa_en", "skrot_en")),
        ("/admin/bpp/dyscyplina_naukowa/add/", ("nazwa_en",)),
        (
            "/admin/bpp/tryb_openaccess_wydawnictwo_ciagle/add/",
            ("nazwa_en", "skrot_en"),
        ),
        (
            "/admin/bpp/tryb_openaccess_wydawnictwo_zwarte/add/",
            ("nazwa_en", "skrot_en"),
        ),
        ("/admin/bpp/czas_udostepnienia_openaccess/add/", ("nazwa_en", "skrot_en")),
        ("/admin/bpp/licencja_openaccess/add/", ("nazwa_en", "skrot_en")),
        ("/admin/bpp/wersja_tekstu_openaccess/add/", ("nazwa_en", "skrot_en")),
        ("/admin/bpp/rodzajjednostki/add/", ("nazwa_en", "skrot_en")),
    ],
)
def test_slowniki_zakladka_en_druga(admin_client, url, pola):
    tresc = admin_client.get(url).content.decode("utf-8")
    assert _zakladki(tresc) == ["Ogólne", "EN"]
    for pole in pola:
        assert f'name="{pole}"' in tresc


@pytest.mark.django_db
def test_tytul_bez_wspolnego_skrotu_en(admin_client):
    """Tytuł ma po angielsku skróty „przed” i „po” nazwisku — wspólnego
    ``skrot_en`` w formularzu nie ma."""
    tresc = admin_client.get("/admin/bpp/tytul/add/").content.decode("utf-8")
    assert 'name="skrot_en"' not in tresc
