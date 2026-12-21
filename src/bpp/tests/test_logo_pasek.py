"""FD#746: logo uczelni na pasku menu — plik, kadr i wygląd z danych uczelni."""

import importlib
import io
import json

import pytest
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from lxml import etree
from PIL import Image

from bpp.models import MotywWersja, MotywWlasny, MotywZapisany, Uczelnia
from bpp.motyw_kompilator import bez_obrazkow, wstepna_walidacja
from bpp.util.logo_pasek import (
    KOMUNIKAT_SVG_BEZ_WYMIAROW,
    KadrLogo,
    odswiez_logo_paska,
    parsuj_kadr,
    przetworz_bitmape,
    przetworz_svg,
    waliduj_kadr_dla_pliku,
    zapis_kadru,
)

SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">'
    b'<rect width="100%" height="100%" fill="#fff"/>'
    b'<circle cx="50" cy="50" r="40" fill="#c00"/></svg>'
)
SVG_BEZ_VIEWBOX = (
    b'<svg xmlns="http://www.w3.org/2000/svg" width="200px" height="100">'
    b'<circle cx="50" cy="50" r="40"/></svg>'
)
SVG_BEZ_WYMIAROW = (
    b'<svg xmlns="http://www.w3.org/2000/svg"><circle cx="5" cy="5" r="4"/></svg>'
)


def _png(szer=200, wys=100, tlo=(255, 255, 255, 255)):
    obraz = Image.new("RGBA", (szer, wys), tlo)
    # Czerwony kwadrat 40×40 w lewej połowie.
    for x in range(30, 70):
        for y in range(30, 70):
            obraz.putpixel((x, y), (200, 0, 0, 255))
    bufor = io.BytesIO()
    obraz.save(bufor, format="PNG")
    return bufor.getvalue()


def _korzen(dane):
    return etree.fromstring(dane)


# --- kadr ----------------------------------------------------------------------


@pytest.mark.parametrize("tekst", ["", "  ", "0,0,1,1", "0,0,1.0004,1"])
def test_parsuj_kadr_caly_albo_pusty(tekst):
    assert parsuj_kadr(tekst) is None


@pytest.mark.parametrize(
    "tekst", ["a,b,c,d", "0,0,1", "-0.1,0,0.5,0.5", "0.9,0,0.5,0.5", "0,0,0.01,1"]
)
def test_parsuj_kadr_odrzuca_zle(tekst):
    with pytest.raises(ValidationError):
        parsuj_kadr(tekst)


def test_kadr_tam_i_z_powrotem():
    kadr = parsuj_kadr("0.1,0.25,0.5,0.5")
    assert kadr == KadrLogo(0.1, 0.25, 0.5, 0.5)
    assert zapis_kadru(kadr) == "0.1,0.25,0.5,0.5"


# --- SVG -----------------------------------------------------------------------


def test_svg_kadr_zaweza_viewbox():
    wynik = _korzen(przetworz_svg(SVG, KadrLogo(0, 0, 0.5, 1)))
    assert wynik.get("viewBox") == "0 0 100 100"
    assert (wynik.get("width"), wynik.get("height")) == ("100", "100")
    # Rysunek zostaje w pliku (nie jest wycinany).
    assert len(wynik.findall("{http://www.w3.org/2000/svg}circle")) == 1


def test_svg_bez_viewbox_bierze_wymiary():
    wynik = _korzen(przetworz_svg(SVG_BEZ_VIEWBOX, KadrLogo(0.5, 0, 0.5, 0.5)))
    assert wynik.get("viewBox") == "100 0 100 50"


def test_svg_bez_wymiarow_nie_da_sie_przyciac():
    with pytest.raises(ValidationError) as e:
        przetworz_svg(SVG_BEZ_WYMIAROW, KadrLogo(0, 0, 0.5, 0.5))
    assert KOMUNIKAT_SVG_BEZ_WYMIAROW in e.value.messages
    # Bez kadru (samo usuwanie tła) — bez błędu.
    przetworz_svg(SVG_BEZ_WYMIAROW, None, usun_biale_tlo=True)


def test_svg_usuwa_bialy_prostokat_tla():
    wynik = _korzen(przetworz_svg(SVG, None, usun_biale_tlo=True))
    assert wynik.findall("{http://www.w3.org/2000/svg}rect") == []
    assert len(wynik.findall("{http://www.w3.org/2000/svg}circle")) == 1


def test_svg_nie_usuwa_malego_bialego_prostokata():
    svg = (
        b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">'
        b'<rect width="20" height="20" fill="white"/></svg>'
    )
    wynik = _korzen(przetworz_svg(svg, None, usun_biale_tlo=True))
    assert len(wynik.findall("{http://www.w3.org/2000/svg}rect")) == 1


# --- bitmapa -------------------------------------------------------------------


def test_bitmapa_kadr_i_biale_tlo():
    dane = przetworz_bitmape(
        io.BytesIO(_png()), KadrLogo(0, 0, 0.5, 1), usun_biale_tlo=True
    )
    with Image.open(io.BytesIO(dane)) as obraz:
        assert obraz.format == "PNG"
        assert obraz.size == (100, 100)
        assert obraz.getpixel((0, 0))[3] == 0  # tło przezroczyste
        assert obraz.getpixel((50, 50)) == (200, 0, 0, 255)


def test_bitmapa_bez_usuwania_tla_zostaje_biala():
    dane = przetworz_bitmape(io.BytesIO(_png()), KadrLogo(0, 0, 0.5, 1))
    with Image.open(io.BytesIO(dane)) as obraz:
        assert obraz.getpixel((0, 0)) == (255, 255, 255, 255)


def test_bitmapa_zmniejszana_do_wysokosci_paska():
    dane = przetworz_bitmape(io.BytesIO(_png(800, 400)), None)
    with Image.open(io.BytesIO(dane)) as obraz:
        assert obraz.size == (336, 168)


def test_walidacja_kadru_dla_svg_bez_wymiarow():
    plik = SimpleUploadedFile("logo.svg", SVG_BEZ_WYMIAROW)
    with pytest.raises(ValidationError):
        waliduj_kadr_dla_pliku(plik, "0,0,0.5,0.5")
    waliduj_kadr_dla_pliku(plik, "")  # bez kadru — w porządku
    waliduj_kadr_dla_pliku(SimpleUploadedFile("logo.svg", SVG), "0,0,0.5,0.5")


# --- model ---------------------------------------------------------------------


@pytest.mark.django_db
def test_zapis_uczelni_przycina_logo(uczelnia):
    uczelnia.logo_svg.save("logo.svg", ContentFile(SVG), save=False)
    uczelnia.save()
    assert not uczelnia.logo_pasek
    assert uczelnia.logo_na_pasku_url == uczelnia.logo_svg.url

    uczelnia.logo_kadr = "0,0,0.5,1"
    uczelnia.save()
    uczelnia.refresh_from_db()
    assert uczelnia.logo_pasek.name.startswith("logo_pasek/logo-pasek-")
    assert uczelnia.logo_na_pasku_url == uczelnia.logo_pasek.url
    with uczelnia.logo_pasek.open("rb") as f:
        assert _korzen(f.read()).get("viewBox") == "0 0 100 100"

    # Ten sam kadr — plik się nie zmienia; bez kadru — znika.
    nazwa = uczelnia.logo_pasek.name
    uczelnia.save()
    assert uczelnia.logo_pasek.name == nazwa
    uczelnia.logo_kadr = ""
    uczelnia.save()
    uczelnia.refresh_from_db()
    assert not uczelnia.logo_pasek
    assert uczelnia.logo_na_pasku_url == uczelnia.logo_svg.url


@pytest.mark.django_db
def test_bez_svg_logo_z_logo_www(uczelnia):
    uczelnia.logo_www.save("logo.png", ContentFile(_png()), save=False)
    uczelnia.logo_usun_biale_tlo = True
    uczelnia.save()
    uczelnia.refresh_from_db()
    assert uczelnia.logo_pasek.name.endswith(".png")
    assert uczelnia.logo_na_pasku_url == uczelnia.logo_pasek.url


@pytest.mark.django_db
def test_zly_kadr_odrzuca_model(uczelnia):
    uczelnia.logo_kadr = "nie,kadr"
    with pytest.raises(ValidationError) as e:
        uczelnia.save()
    assert "logo_kadr" in e.value.message_dict


@pytest.mark.django_db
def test_logo_ciemne_musi_byc_obrazkiem(uczelnia):
    uczelnia.logo_ciemne = SimpleUploadedFile("logo.png", b"to nie png")
    with pytest.raises(ValidationError) as e:
        uczelnia.save()
    assert "logo_ciemne" in e.value.message_dict


@pytest.mark.django_db
def test_klasy_css_logo(uczelnia):
    assert uczelnia.logo_klasy_css == ""
    uczelnia.logo_ramka = "kolo"
    uczelnia.logo_na_ciemnym_pasku = "sylwetka"
    assert uczelnia.logo_klasy_css == (
        " bpp-logo-uczelni--ramka-kolo bpp-logo-uczelni--sylwetka"
    )
    # Osobny plik na ciemny pasek ma pierwszeństwo przed filtrem.
    uczelnia.logo_ciemne.name = "logo_ciemne/x.png"
    assert uczelnia.logo_klasy_css == (
        " bpp-logo-uczelni--ramka-kolo bpp-logo-uczelni--tylko-jasny"
    )


@pytest.mark.django_db
def test_logo_ciemne_z_kadrem_i_ksztaltem(uczelnia):
    uczelnia.logo_ciemne.save("ciemne.png", ContentFile(_png()), save=False)
    uczelnia.save()
    assert not uczelnia.logo_ciemne_pasek
    assert uczelnia.logo_ciemne_url == uczelnia.logo_ciemne.url

    uczelnia.logo_ciemne_kadr = "0,0,0.5,1"
    uczelnia.logo_ciemne_usun_biale_tlo = True
    uczelnia.logo_ciemne_ramka = "duze"
    uczelnia.save()
    uczelnia.refresh_from_db()
    assert uczelnia.logo_ciemne_pasek.name.startswith("logo_pasek/logo-ciemne-")
    assert uczelnia.logo_ciemne_url == uczelnia.logo_ciemne_pasek.url
    # Główne logo bez zmian (brak źródła).
    assert not uczelnia.logo_pasek
    with uczelnia.logo_ciemne_pasek.open("rb") as f:
        obraz = Image.open(f)
        obraz.load()
    assert obraz.size == (100, 100)
    assert obraz.getpixel((0, 0))[3] == 0
    assert uczelnia.logo_ciemne_klasy_css == " bpp-logo-uczelni--ramka-duze"


@pytest.mark.django_db
def test_zly_kadr_ciemnego_logo_odrzuca_model(uczelnia):
    uczelnia.logo_ciemne_kadr = "zle"
    with pytest.raises(ValidationError) as e:
        uczelnia.save()
    assert "logo_ciemne_kadr" in e.value.message_dict


@pytest.mark.django_db
def test_pasek_menu_logo_ciemne_przyciete(client, uczelnia):
    uczelnia.logo_svg.save("logo.svg", ContentFile(SVG), save=False)
    uczelnia.logo_ciemne.save("ciemne.svg", ContentFile(SVG), save=False)
    uczelnia.logo_ciemne_kadr = "0,0,0.5,1"
    uczelnia.logo_ciemne_ramka = "kolo"
    uczelnia.save()
    uczelnia.refresh_from_db()
    tresc = client.get("/").content.decode()
    assert (
        f'<img src="{uczelnia.logo_ciemne_pasek.url}" alt="" hidden '
        'class="bpp-logo-uczelni bpp-logo-uczelni--tylko-ciemny '
        'bpp-logo-uczelni--ramka-kolo">'
    ) in tresc


@pytest.mark.django_db
def test_tlo_obraz_musi_byc_obrazkiem(uczelnia):
    uczelnia.tlo_obraz = SimpleUploadedFile("tlo.png", b"to nie png")
    with pytest.raises(ValidationError) as e:
        uczelnia.save()
    assert "tlo_obraz" in e.value.message_dict


@pytest.mark.django_db
def test_strona_podaje_adres_grafiki_w_tle(client, uczelnia):
    assert "--bpp-grafika-w-tle" not in client.get("/").content.decode()
    uczelnia.tlo_obraz.save("tlo.png", ContentFile(_png()), save=False)
    uczelnia.save()
    tresc = client.get("/").content.decode()
    assert f':root {{ --bpp-grafika-w-tle: url("{uczelnia.tlo_obraz.url}"); }}' in tresc


@pytest.mark.django_db
def test_favicon_z_redagowania_trafia_do_modelu_favicon(uczelnia):
    from django.contrib.sites.models import Site
    from favicon.models import Favicon

    uczelnia.site = Site.objects.get_current()
    uczelnia.save()
    assert not Favicon.objects.exists()

    uczelnia.favicon_ico.save("ikona.png", ContentFile(_png(80, 80)), save=False)
    uczelnia.save()
    fav = Favicon.objects.get(isFavicon=True)
    assert fav.faviconImage.name.endswith(".png")

    # Zapis bez zmiany ikony nie rusza modelu Favicon.
    nazwa = fav.faviconImage.name
    uczelnia.nazwa = "Inna"
    uczelnia.save()
    assert Favicon.objects.get(isFavicon=True).faviconImage.name == nazwa

    uczelnia.favicon_ico = None
    uczelnia.save()
    assert not Favicon.objects.filter(isFavicon=True).exists()


@pytest.mark.django_db
def test_odswiez_bez_logo_nic_nie_robi(uczelnia):
    assert odswiez_logo_paska(uczelnia) is False


@pytest.mark.django_db
def test_pasek_menu_ma_ukryte_logo_uczelni(client, uczelnia):
    uczelnia.logo_svg.save("logo.svg", ContentFile(SVG), save=False)
    uczelnia.logo_ramka = "male"
    uczelnia.save()
    tresc = client.get("/").content.decode()
    assert (
        f'<img src="{uczelnia.logo_svg.url}" alt="" hidden '
        'class="bpp-logo-uczelni bpp-logo-uczelni--ramka-male">'
    ) in tresc


@pytest.mark.django_db
def test_pasek_menu_bez_logo(client, uczelnia):
    assert "bpp-logo-uczelni" not in client.get("/").content.decode()


# --- konfig motywu bez obrazka -------------------------------------------------

PIKSEL = (
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlE"
    "QVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


def test_bez_obrazkow():
    konfig = {"wersja": 1, "logo_uczelni": PIKSEL, "logo_uczelni_szerokosc": 30}
    assert bez_obrazkow(konfig) == {"wersja": 1, "logo_uczelni_na_pasku": True}
    assert bez_obrazkow({"tlo_obraz": PIKSEL}) == {"tlo_obraz_pokaz": True}
    assert bez_obrazkow({"tlo_obraz": PIKSEL, "tlo_obraz_pokaz": False}) == {
        "tlo_obraz_pokaz": False
    }
    assert bez_obrazkow({"logo_uczelni": ""}) == {}
    assert bez_obrazkow(None) is None


def test_wstepna_walidacja_nie_sprawdza_juz_obrazkow():
    assert wstepna_walidacja({"logo_uczelni_na_pasku": True}) is None
    assert wstepna_walidacja({"tlo_obraz": "javascript:alert(1)"}) is None
    assert wstepna_walidacja([]) is not None


@pytest.mark.django_db
def test_zapisz_w_konfiguratorze_nie_zapisuje_obrazka_logo(superuser_client, uczelnia):
    res = superuser_client.post(
        reverse("bpp:konfigurator_wygladu_zapisz"),
        data=json.dumps({"konfig": {"wersja": 1, "logo_uczelni": PIKSEL}}),
        content_type="application/json",
    )
    assert res.status_code == 200, res.content
    konfig = MotywWlasny.objects.get(uczelnia=uczelnia).konfig_roboczy
    assert konfig == {"wersja": 1, "logo_uczelni_na_pasku": True}


@pytest.mark.django_db
def test_konfigurator_dostaje_adres_logo_i_edycji_uczelni(superuser_client, uczelnia):
    uczelnia.logo_svg.save("logo.svg", ContentFile(SVG), save=False)
    uczelnia.save()
    res = superuser_client.get(reverse("bpp:konfigurator_wygladu"))
    stan = res.context["stan_serwera"]
    assert stan["logo_uczelni_url"] == uczelnia.logo_svg.url
    assert stan["tlo_obraz_url"] is None
    assert stan["adres_edycji_uczelni"] == reverse(
        "admin:bpp_uczelnia_change", args=[uczelnia.pk]
    )


# --- migracja danych -----------------------------------------------------------

migracja = importlib.import_module("bpp.migrations.0592_logo_uczelni_z_konfiguratora")


def test_migracja_bez_obrazkow():
    assert migracja.bez_obrazkow({"a": 1}) is None
    assert migracja.bez_obrazkow(
        {"logo_uczelni": PIKSEL, "logo_uczelni_szerokosc": 1}
    ) == {"logo_uczelni_na_pasku": True}
    assert migracja.bez_obrazkow({"logo_uczelni": "", "tlo_obraz": PIKSEL}) == {
        "logo_uczelni_na_pasku": False,
        "tlo_obraz_pokaz": True,
    }


@pytest.mark.django_db
def test_migracja_przenosi_obrazki_z_zastosowanego_motywu(uczelnia):
    import base64

    svg_url = "data:image/svg+xml;base64," + base64.b64encode(SVG).decode()
    MotywWlasny.objects.create(
        uczelnia=uczelnia,
        konfig={"wersja": 1, "logo_uczelni": svg_url, "tlo_obraz": PIKSEL},
    )
    MotywWersja.objects.create(
        uczelnia=uczelnia, konfig={"logo_uczelni": svg_url, "x": 1}
    )
    MotywZapisany.objects.create(
        uczelnia=uczelnia, nazwa="a", konfig={"logo_uczelni": ""}
    )

    from django.apps import apps

    migracja.przenies(apps, None)

    uczelnia.refresh_from_db()
    assert uczelnia.logo_svg.name.startswith("logo_svg/logo-z-konfiguratora-")
    with uczelnia.logo_svg.open("rb") as f:
        assert f.read() == SVG
    assert uczelnia.tlo_obraz.name.startswith("tlo/tlo-z-konfiguratora-")
    assert MotywWlasny.objects.get(uczelnia=uczelnia).konfig == {
        "wersja": 1,
        "logo_uczelni_na_pasku": True,
        "tlo_obraz_pokaz": True,
    }
    assert MotywWersja.objects.get(uczelnia=uczelnia).konfig == {
        "x": 1,
        "logo_uczelni_na_pasku": True,
    }
    assert MotywZapisany.objects.get(uczelnia=uczelnia).konfig == {
        "logo_uczelni_na_pasku": False
    }


@pytest.mark.django_db
def test_migracja_nie_nadpisuje_logo_z_redagowania(uczelnia):
    uczelnia.logo_www.save("wlasne.png", ContentFile(b"x"), save=False)
    uczelnia.save()
    wypisane = []
    przeniesione = migracja.przenies_obrazek(
        Uczelnia.objects.get(pk=uczelnia.pk),
        "logo_uczelni",
        PIKSEL,
        wypisz=wypisane.append,
    )
    assert przeniesione is None
    uczelnia.refresh_from_db()
    assert uczelnia.logo_www.name.startswith("logo/wlasne")
    assert "ma już plik" in wypisane[0]


@pytest.mark.django_db
def test_migracja_bitmapa_do_logo_www(uczelnia):
    wynik = migracja.przenies_obrazek(
        uczelnia, "logo_uczelni", PIKSEL, wypisz=lambda _: None
    )
    assert wynik == "logo_www"
    uczelnia.refresh_from_db()
    assert uczelnia.logo_www.name.endswith(".png")


@pytest.mark.django_db
def test_migracja_pomija_niebezpieczne_svg(uczelnia):
    import base64

    zle = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    url = "data:image/svg+xml;base64," + base64.b64encode(zle).decode()
    wynik = migracja.przenies_obrazek(uczelnia, "tlo_obraz", url, wypisz=print)
    assert wynik is None
    uczelnia.refresh_from_db()
    assert not uczelnia.tlo_obraz


# --- moduł redagowania ---------------------------------------------------------


@pytest.mark.django_db
def test_edycja_uczelni_ma_edytor_kadru_logo(admin_client, uczelnia):
    uczelnia.logo_svg.save("logo.svg", ContentFile(SVG), save=False)
    uczelnia.save()
    res = admin_client.get(reverse("admin:bpp_uczelnia_change", args=[uczelnia.pk]))
    tresc = res.content.decode()
    assert 'id="id_logo_kadr-edytor"' in tresc
    assert 'id="id_logo_ciemne_kadr-edytor"' in tresc
    assert uczelnia.logo_svg.url in tresc
    assert "bpp/js/admin-kadr-logo" in tresc
    for pole in (
        "logo_usun_biale_tlo",
        "logo_ramka",
        "logo_ciemne",
        "logo_ciemne_usun_biale_tlo",
        "logo_ciemne_ramka",
        "tlo_obraz",
    ):
        assert f'name="{pole}"' in tresc


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("svg", "kadr", "blad"),
    [
        (SVG_BEZ_WYMIAROW, "0,0,0.5,0.5", True),
        (SVG_BEZ_WYMIAROW, "", False),
        (SVG, "0,0,0.5,0.5", False),
    ],
)
def test_formularz_uczelni_sprawdza_kadr_svg(uczelnia, svg, kadr, blad):
    from django.forms import modelform_factory

    from bpp.admin.uczelnia import UczelniaAdminForm

    Formularz = modelform_factory(
        Uczelnia, form=UczelniaAdminForm, fields=["logo_svg", "logo_kadr"]
    )
    form = Formularz(
        data={"logo_kadr": kadr},
        files={"logo_svg": SimpleUploadedFile("logo.svg", svg)},
        instance=uczelnia,
    )
    form.is_valid()
    assert ("logo_kadr" in form.errors) is blad


# --- podgląd grafiki w tle -----------------------------------------------------


def test_ustawienia_tla_z_motywu_albo_domyslne():
    from bpp.admin.widgets.grafika_w_tle import ustawienia_tla

    assert ustawienia_tla(None) == {
        "pozycja": "prawy-dolny",
        "rozmiar": "sredni",
        "widocznosc": "30",
        "z_motywu": False,
    }
    konfig = {
        "tlo_obraz_pokaz": True,
        "tlo_pozycja": "kafelki",
        "tlo_rozmiar": "zly",
        "tlo_widocznosc": 60,
    }
    assert ustawienia_tla(konfig) == {
        "pozycja": "kafelki",
        "rozmiar": "sredni",
        "widocznosc": "60",
        "z_motywu": True,
    }


@pytest.mark.django_db
def test_edycja_uczelni_ma_makiete_grafiki_w_tle(admin_client, uczelnia):
    uczelnia.tlo_obraz.save("tlo.png", ContentFile(_png()), save=False)
    uczelnia.save()
    MotywWlasny.objects.create(
        uczelnia=uczelnia,
        konfig={"tlo_obraz_pokaz": True, "tlo_pozycja": "lewy-gorny"},
    )
    res = admin_client.get(reverse("admin:bpp_uczelnia_change", args=[uczelnia.pk]))
    tresc = res.content.decode()
    assert f'data-adres-pliku="{uczelnia.tlo_obraz.url}"' in tresc
    assert "&quot;pozycja&quot;: &quot;lewy-gorny&quot;" in tresc
    assert 'data-grafika-tla-makieta="jasna"' in tresc
    assert 'data-grafika-tla-makieta="ciemna"' in tresc
    assert "jak w zastosowanym motywie" in tresc
    assert "bpp/js/admin-grafika-w-tle" in tresc


@pytest.mark.django_db
def test_konfigurator_podaje_aktualne_obrazki_uczelni(superuser_client, uczelnia):
    url = reverse("bpp:konfigurator_wygladu_obrazy_uczelni")
    dane = superuser_client.get(url).json()
    assert dane["tlo_obraz_url"] is None
    uczelnia.tlo_obraz.save("tlo.png", ContentFile(_png()), save=False)
    uczelnia.save()
    res = superuser_client.get(url)
    assert res["Cache-Control"] == "no-store"
    assert res.json()["tlo_obraz_url"] == uczelnia.tlo_obraz.url


@pytest.mark.django_db
def test_obrazki_uczelni_tylko_dla_konfiguratora(client, uczelnia):
    res = client.get(reverse("bpp:konfigurator_wygladu_obrazy_uczelni"))
    assert res.status_code in (302, 403)


@pytest.mark.django_db
def test_zapis_uczelni_w_adminie_zostawia_znak_dla_konfiguratora(
    admin_client, uczelnia
):
    from bpp.admin.uczelnia import UczelniaAdmin

    url = reverse("admin:bpp_uczelnia_change", args=[uczelnia.pk])
    res = admin_client.get(url)
    assert UczelniaAdmin.CIASTECZKO_ZAPISU not in res.cookies
    assert "bpp/js/dane-uczelni-zapisane" in res.content.decode()

    from django.contrib import admin as django_admin

    model_admin = django_admin.site._registry[Uczelnia]
    request = res.wsgi_request
    odpowiedz = model_admin.response_change(request, uczelnia)
    assert odpowiedz.cookies[UczelniaAdmin.CIASTECZKO_ZAPISU]["max-age"] == 120
