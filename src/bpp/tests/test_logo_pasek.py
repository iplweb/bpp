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
from bpp.motyw_kompilator import bez_wycofanego_logo, wstepna_walidacja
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


def test_bez_wycofanego_logo():
    konfig = {"wersja": 1, "logo_uczelni": PIKSEL, "logo_uczelni_szerokosc": 30}
    assert bez_wycofanego_logo(konfig) == {"wersja": 1, "logo_uczelni_na_pasku": True}
    assert bez_wycofanego_logo({"logo_uczelni": ""}) == {}
    assert bez_wycofanego_logo(None) is None


def test_wstepna_walidacja_nie_sprawdza_juz_logo():
    assert wstepna_walidacja({"logo_uczelni_na_pasku": True}) is None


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
    assert stan["adres_edycji_uczelni"] == reverse(
        "admin:bpp_uczelnia_change", args=[uczelnia.pk]
    )


# --- migracja danych -----------------------------------------------------------

migracja = importlib.import_module("bpp.migrations.0592_logo_uczelni_z_konfiguratora")


def test_migracja_bez_logo():
    assert migracja.bez_logo({"a": 1}) is None
    assert migracja.bez_logo({"logo_uczelni": PIKSEL, "logo_uczelni_szerokosc": 1}) == {
        "logo_uczelni_na_pasku": True
    }
    assert migracja.bez_logo({"logo_uczelni": ""}) == {"logo_uczelni_na_pasku": False}


@pytest.mark.django_db
def test_migracja_przenosi_logo_do_uczelni(uczelnia):
    import base64

    svg_url = "data:image/svg+xml;base64," + base64.b64encode(SVG).decode()
    MotywWlasny.objects.create(
        uczelnia=uczelnia, konfig={"wersja": 1, "logo_uczelni": svg_url}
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
    assert MotywWlasny.objects.get(uczelnia=uczelnia).konfig == {
        "wersja": 1,
        "logo_uczelni_na_pasku": True,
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
    uczelnia.logo_svg.save("wlasne.svg", ContentFile(SVG), save=False)
    uczelnia.save()
    wypisane = []
    przeniesione = migracja.przenies_logo(
        Uczelnia.objects.get(pk=uczelnia.pk), PIKSEL, wypisz=wypisane.append
    )
    assert przeniesione is None
    uczelnia.refresh_from_db()
    assert uczelnia.logo_svg.name.startswith("logo_svg/wlasne")
    assert not uczelnia.logo_www
    assert "ma już logo" in wypisane[0]


@pytest.mark.django_db
def test_migracja_bitmapa_do_logo_www(uczelnia):
    assert migracja.przenies_logo(uczelnia, PIKSEL, wypisz=lambda _: None) == (
        "logo_www"
    )
    uczelnia.refresh_from_db()
    assert uczelnia.logo_www.name.endswith(".png")


@pytest.mark.django_db
def test_migracja_pomija_niebezpieczne_svg(uczelnia):
    import base64

    zle = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    url = "data:image/svg+xml;base64," + base64.b64encode(zle).decode()
    assert migracja.przenies_logo(uczelnia, url, wypisz=lambda _: None) is None
    uczelnia.refresh_from_db()
    assert not uczelnia.logo_svg


# --- moduł redagowania ---------------------------------------------------------


@pytest.mark.django_db
def test_edycja_uczelni_ma_edytor_kadru_logo(admin_client, uczelnia):
    uczelnia.logo_svg.save("logo.svg", ContentFile(SVG), save=False)
    uczelnia.save()
    res = admin_client.get(reverse("admin:bpp_uczelnia_change", args=[uczelnia.pk]))
    tresc = res.content.decode()
    assert 'id="logo-na-pasku"' in tresc
    assert f'data-adres-svg="{uczelnia.logo_svg.url}"' in tresc
    assert "bpp/js/admin-kadr-logo" in tresc
    for pole in ("logo_usun_biale_tlo", "logo_ramka", "logo_ciemne"):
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
