"""FD 669: angielskie nazwy jednostek i uczelni, porady i nazwa systemu.

Jednostka i uczelnia mają opcjonalne pole „Nazwa angielska”. W wersji
angielskiej strony pokazujemy je zamiast nazwy polskiej (gdy wpisane);
w polskiej i w panelu redagowania — zawsze nazwę polską.
"""

import pytest
from django.conf import settings
from django.utils import translation

from bpp.models import Jednostka
from bpp.porady import PORADY, wersja_porad
from django_bpp.jezyk import NAZWA_SYSTEMU, nazwa_systemu, tytul_serwisu


def _pobierz(client, url, jezyk=None):
    if jezyk:
        client.cookies[settings.LANGUAGE_COOKIE_NAME] = jezyk
    odpowiedz = client.get(url, follow=True)
    assert odpowiedz.status_code == 200
    return odpowiedz.content.decode("utf-8")


@pytest.fixture
def jednostka_en(uczelnia):
    return Jednostka.objects.create(
        nazwa="Katedra Fizjologii FD669",
        nazwa_en="Department of Physiology FD669",
        skrot="KFF669",
        uczelnia=uczelnia,
        aktualna=True,
        widoczna=True,
    )


# --- Model --------------------------------------------------------------------


@pytest.mark.django_db
def test_nazwa_wyswietlana_wg_jezyka(jednostka_en):
    with translation.override("pl"):
        assert jednostka_en.nazwa_wyswietlana == "Katedra Fizjologii FD669"
        assert "Katedra Fizjologii FD669" in str(jednostka_en)
    with translation.override("en"):
        assert jednostka_en.nazwa_wyswietlana == "Department of Physiology FD669"
        assert "Department of Physiology FD669" in str(jednostka_en)


@pytest.mark.django_db
def test_bez_nazwy_angielskiej_po_angielsku_nazwa_polska(jednostka_en):
    jednostka_en.nazwa_en = ""
    with translation.override("en"):
        assert jednostka_en.nazwa_wyswietlana == "Katedra Fizjologii FD669"


@pytest.mark.django_db
def test_uczelnia_nazwa_dopelniacz_po_angielsku(uczelnia):
    uczelnia.nazwa = "Uniwersytet Testowy"
    uczelnia.nazwa_dopelniacz_field = "Uniwersytetu Testowego"
    uczelnia.nazwa_en = "Test University"
    with translation.override("pl"):
        assert uczelnia.nazwa_dopelniacz() == "Uniwersytetu Testowego"
        assert str(uczelnia) == "Uniwersytet Testowy"
    with translation.override("en"):
        # Forma dzierżawcza utworzona z nazwy angielskiej.
        assert uczelnia.nazwa_dopelniacz() == "Test University's"
        assert str(uczelnia) == "Test University"
        # Bez nazwy angielskiej: mianownik polski, nie dopełniacz.
        uczelnia.nazwa_en = ""
        assert uczelnia.nazwa_dopelniacz() == "Uniwersytet Testowy"


# --- Strony publiczne ---------------------------------------------------------


@pytest.mark.django_db
def test_strona_jednostki_nazwa_angielska(client, jednostka_en):
    url = jednostka_en.get_absolute_url()
    tresc = _pobierz(client, url, "en")
    assert "Department of Physiology FD669" in tresc.split("</title>")[0]
    assert '<h1 class="jednostka__title">Department of Physiology FD669' in tresc
    tresc_pl = _pobierz(client, url, "pl")
    assert "Department of Physiology FD669" not in tresc_pl
    assert "Katedra Fizjologii FD669" in tresc_pl


@pytest.mark.django_db
def test_lista_jednostek_nazwa_angielska(client, jednostka_en):
    tresc = _pobierz(client, "/bpp/jednostki/", "en")
    assert "Department of Physiology FD669" in tresc
    assert "Department of Physiology FD669" not in _pobierz(
        client, "/bpp/jednostki/", "pl"
    )


@pytest.mark.django_db
def test_strona_autora_jednostka_po_angielsku(client, jednostka_en, autor_jan_kowalski):
    autor_jan_kowalski.dodaj_jednostke(jednostka_en)
    autor_jan_kowalski.refresh_from_db()
    url = autor_jan_kowalski.get_absolute_url()
    assert "Department of Physiology FD669" in _pobierz(client, url, "en")
    assert "Department of Physiology FD669" not in _pobierz(client, url, "pl")


@pytest.mark.django_db
def test_strona_glowna_nazwa_uczelni_i_systemu(client, uczelnia):
    uczelnia.nazwa_en = "Test University FD669"
    uczelnia.tytul_strony_glownej = NAZWA_SYSTEMU["pl"]
    uczelnia.save()
    tresc = _pobierz(client, "/", "en")
    assert "Test University FD669" in tresc
    assert NAZWA_SYSTEMU["en"] in tresc
    assert "Bibliografia Publikacji Pracowników" not in tresc.split("</title>")[0]
    tresc_pl = _pobierz(client, "/", "pl")
    assert "Test University FD669" not in tresc_pl
    assert NAZWA_SYSTEMU["en"] not in tresc_pl


@pytest.mark.django_db
def test_wlasny_tytul_strony_glownej_bez_zmian(client, uczelnia):
    uczelnia.tytul_strony_glownej = "Repozytorium dorobku FD669"
    uczelnia.save()
    assert "Repozytorium dorobku FD669" in _pobierz(client, "/", "en")


@pytest.mark.django_db
def test_panel_redagowania_nazwa_polska(admin_client, jednostka_en):
    admin_client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
    odpowiedz = admin_client.get(
        f"/admin/bpp/jednostka/{jednostka_en.pk}/change/", follow=True
    )
    tresc = odpowiedz.content.decode("utf-8")
    assert 'name="nazwa_en"' in tresc
    assert "Nazwa angielska" in tresc


# --- Nazwa systemu i porady --------------------------------------------------


def test_nazwa_systemu_i_tytul_serwisu():
    with translation.override("pl"):
        assert nazwa_systemu() == "Bibliografia Publikacji Pracowników"
        assert tytul_serwisu("UT") == "Bibliografia Publikacji UT"
    with translation.override("en"):
        assert nazwa_systemu() == "Bibliography of Staff Publications (BPP)"
        assert tytul_serwisu("UT") == "Bibliography of Staff Publications (BPP) – UT"


def test_porady_po_angielsku():
    with translation.override("en"):
        teksty = [str(p.tekst) for p in PORADY]
        linki = {str(p.link_tekst) for p in PORADY}
    assert any("quick search" in t for t in teksty)
    assert "How does it work?" in linki
    # Żadna porada nie zostaje po polsku.
    for tekst in teksty:
        assert not any(z in tekst for z in "ąęłśżźćń"), tekst


def test_wersja_porad_niezalezna_od_jezyka():
    wersja_porad.cache_clear()
    with translation.override("en"):
        en = wersja_porad()
    wersja_porad.cache_clear()
    with translation.override("pl"):
        pl = wersja_porad()
    assert en == pl


# --- Słowniki: charakter formalny, typ KBN, język, tytuł ----------------------


def _url_pracy(praca):
    from django.contrib.contenttypes.models import ContentType
    from django.urls import reverse

    ct = ContentType.objects.get_for_model(praca)
    return reverse("bpp:browse_praca", args=(ct.pk, praca.pk))


@pytest.mark.django_db
def test_strona_pracy_slowniki_po_angielsku(client, wydawnictwo_ciagle):
    cf = wydawnictwo_ciagle.charakter_formalny
    cf.nazwa_en = "Journal article FD669"
    cf.save()
    jezyk = wydawnictwo_ciagle.jezyk
    jezyk.nazwa_en = "Language FD669"
    jezyk.save()
    url = _url_pracy(wydawnictwo_ciagle)
    tresc = _pobierz(client, url, "en")
    assert "Journal article FD669" in tresc
    assert "Language FD669" in tresc
    tresc_pl = _pobierz(client, url, "pl")
    assert "Journal article FD669" not in tresc_pl
    assert cf.nazwa in tresc_pl


@pytest.mark.django_db
def test_tytul_naukowy_skrot_angielski(autor_jan_kowalski):
    tytul = autor_jan_kowalski.tytul
    assert tytul is not None
    tytul.skrot_en = "PhD FD669"
    tytul.save()
    autor_jan_kowalski.refresh_from_db()
    with translation.override("en"):
        assert "PhD FD669" in str(autor_jan_kowalski)
    with translation.override("pl"):
        assert "PhD FD669" not in str(autor_jan_kowalski)


@pytest.mark.django_db
def test_filtr_nazwa_slownika_i_czyszczenie_cache(charaktery_formalne):
    from bpp.models import Charakter_Formalny
    from bpp.templatetags.jezyk_danych import nazwa_slownika

    cf = Charakter_Formalny.objects.first()
    with translation.override("en"):
        assert nazwa_slownika(cf.nazwa, "charakter_formalny") == cf.nazwa
        cf.nazwa_en = "Translated FD669"
        cf.save()  # sygnał czyści słownik w cache
        assert nazwa_slownika(cf.nazwa, "charakter_formalny") == "Translated FD669"
    with translation.override("pl"):
        assert nazwa_slownika(cf.nazwa, "charakter_formalny") == cf.nazwa


@pytest.mark.django_db
@pytest.mark.parametrize(
    "url",
    [
        "/admin/bpp/charakter_formalny/add/",
        "/admin/bpp/typ_kbn/add/",
        "/admin/bpp/tytul/add/",
        "/admin/bpp/jezyk/add/",
        "/admin/bpp/dyscyplina_naukowa/add/",
        "/admin/bpp/funkcja_autora/add/",
        "/admin/bpp/typ_odpowiedzialnosci/add/",
    ],
)
def test_admin_fieldset_wersja_angielska(admin_client, url):
    tresc = admin_client.get(url).content.decode("utf-8")
    assert 'data-grp-tab="en">EN<' in tresc
    assert 'name="nazwa_en"' in tresc


@pytest.mark.django_db
def test_podzial_wydawcy_po_angielsku():
    from bpp.podzial_wydawcy import _z_liczba

    with translation.override("en"):
        assert _z_liczba(1, "książka") == "1 book"
        assert _z_liczba(5, "rozdział") == "5 chapters"
    with translation.override("pl"):
        assert _z_liczba(5, "książka") == "5 książek"


# --- Dymek autora i typy prac -------------------------------------------------


@pytest.mark.django_db
def test_dymek_autora_po_angielsku(jednostka_en):
    from types import SimpleNamespace

    from bpp.templatetags.prace import opis_afiliacji_autora

    jednostka_en.skupia_pracownikow = True
    autor = SimpleNamespace(
        autor=None, jednostka=jednostka_en, afiliuje=True, dyscyplina_naukowa=None
    )
    with translation.override("en"):
        linie = opis_afiliacji_autora(autor)
    assert linie[0].startswith("Affiliation: Department of Physiology FD669, ")
    with translation.override("pl"):
        linie = opis_afiliacji_autora(autor)
    assert linie[0].startswith("Afiliacja: Katedra Fizjologii FD669, ")


@pytest.mark.django_db
def test_typy_prac_na_stronie_jednostki_po_angielsku(client, jednostka_en):
    tresc = _pobierz(client, f"/bpp/jednostka/{jednostka_en.slug}/", "en")
    # Wartość pola zostaje polska (wyszukiwarka), etykieta po angielsku.
    assert 'name="typ" value="publikacje"' in tresc
    assert "<span>publications</span>" in tresc
    assert "<span>publikacje</span>" not in tresc
