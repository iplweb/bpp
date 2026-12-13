"""Tabela „Profile autorów” i edytor biogramu w module redagowania."""

import io

import pytest
from django.contrib.admin.models import LogEntry
from django.contrib.admin.sites import site
from django.contrib.auth.models import Group
from django.test import RequestFactory
from django.urls import reverse
from model_bakery import baker
from PIL import Image
from reversion.models import Version

from bpp.admin.autor import AutorForm
from bpp.admin.profil_autora import ProfilAutoraAdmin, ProfilAutoraForm
from bpp.models import Autor, ProfilAutora, Typ_Identyfikatora_Autora, Uczelnia
from bpp.util.edytor_biogramu import BiogramAdminField
from bpp.util.obrazy import ROZMIAR_ZDJECIA_AUTORA

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.usefixtures("typy_identyfikatorow_autora"),
]

LISTA = "admin:bpp_profilautora_changelist"
ZMIANA = "admin:bpp_profilautora_change"


def _dane(**kw):
    dane = {
        "biogram": "",
        "www": "",
        "wybrane_publikacje-TOTAL_FORMS": "0",
        "wybrane_publikacje-INITIAL_FORMS": "0",
        "identyfikatory-TOTAL_FORMS": "0",
        "identyfikatory-INITIAL_FORMS": "0",
    }
    return {**dane, **kw}


def _autor(**kw):
    return baker.make(Autor, **{"nazwisko": "Kowalska", "imiona": "Ewa", **kw})


def test_lista_pokazuje_profil(admin_client):
    autor = _autor(biogram="<h2>Tytuł</h2>\n<p><b>Badaczka</b> gwiazd</p>")
    _autor(nazwisko="Bezbiogramowa")
    res = admin_client.get(reverse(LISTA))
    tresc = res.content.decode()
    assert res.status_code == 200
    assert "Tytuł Badaczka gwiazd" in tresc
    assert "Bezbiogramowa" in tresc
    assert reverse(ZMIANA, args=[autor.pk]) in tresc


def test_lista_filtr_biogramu(admin_client):
    _autor(nazwisko="Opisana", biogram="jest")
    _autor(nazwisko="Pusta", biogram="")
    z_biogramem = admin_client.get(reverse(LISTA), {"biogram": "tak"})
    assert [a.nazwisko for a in z_biogramem.context["cl"].result_list] == ["Opisana"]
    bez = admin_client.get(reverse(LISTA), {"biogram": "nie"})
    assert [a.nazwisko for a in bez.context["cl"].result_list] == ["Pusta"]


def test_lista_filtr_zdjecia_obejmuje_null_i_pusty(admin_client):
    _autor(nazwisko="Null", zdjecie=None)
    _autor(nazwisko="Pusty", zdjecie="")
    _autor(nazwisko="Ze", zdjecie="autor_zdjecia/a.webp")
    res = admin_client.get(reverse(LISTA), {"zdjecie": "nie"})
    assert {a.nazwisko for a in res.context["cl"].result_list} == {"Null", "Pusty"}


def test_lista_bez_autorow_z_kosza(admin_client):
    _autor(nazwisko="Wkoszu").delete()
    res = admin_client.get(reverse(LISTA))
    assert list(res.context["cl"].result_list) == []


def test_formularz_pokazuje_markdown_jako_html(admin_client):
    autor = _autor(biogram="**gruby**", biogram_format="md")
    tresc = admin_client.get(reverse(ZMIANA, args=[autor.pk])).content.decode()
    assert "data-mce-conf" in tresc
    assert "&lt;strong&gt;gruby&lt;/strong&gt;" in tresc
    assert 'name="biogram_format"' not in tresc


def test_zapis_biogramu(admin_client, admin_user):
    autor = _autor(biogram="stary", biogram_format="md")
    res = admin_client.post(
        reverse(ZMIANA, args=[autor.pk]),
        _dane(biogram="<p>Nowy <u>opis</u></p><script>alert(1)</script>"),
    )
    assert res.status_code == 302
    assert res.url == reverse(LISTA)
    autor.refresh_from_db()
    assert autor.biogram == "<p>Nowy <u>opis</u></p>"
    assert autor.biogram_format == "html"
    assert autor.nazwisko == "Kowalska"

    # Historia jest historią autora: stan „przed” i „po”.
    wersje = list(Version.objects.get_for_object(autor))
    assert [w.field_dict["biogram"] for w in wersje] == [autor.biogram, "stary"]
    assert wersje[0].revision.user == admin_user
    assert "Biogram" in wersje[0].revision.comment
    wpis = LogEntry.objects.get()
    assert wpis.content_type.model == "autor"


def test_zapis_bez_zmian_zostawia_markdown(admin_client):
    md = "**gruby** & 1 < 2\n\n- raz\n- dwa"
    autor = _autor(biogram=md, biogram_format="md")
    # Tak TinyMCE serializuje ten sam dokument (inne wcięcia i encje).
    html = (
        "<p><strong>gruby</strong> &amp; 1 &lt; 2</p>\n"
        "<ul>\n  <li>raz</li>\n  <li>dwa</li>\n</ul>"
    )
    admin_client.post(reverse(ZMIANA, args=[autor.pk]), _dane(biogram=html))
    autor.refresh_from_db()
    assert (autor.biogram, autor.biogram_format) == (md, "md")


def test_wyczyszczenie_biogramu(admin_client):
    autor = _autor(biogram="tekst", biogram_format="md")
    admin_client.post(reverse(ZMIANA, args=[autor.pk]), _dane())
    autor.refresh_from_db()
    assert autor.biogram == ""


def test_bledny_formularz_nie_zapisuje_ani_nie_tworzy_wersji(admin_client):
    autor = _autor(biogram="tekst")
    res = admin_client.post(
        reverse(ZMIANA, args=[autor.pk]),
        _dane(
            biogram="<p>x</p>",
            **{
                "identyfikatory-TOTAL_FORMS": "1",
                "identyfikatory-0-typ": str(
                    Typ_Identyfikatora_Autora.objects.get(nazwa="Scopus Author ID").pk
                ),
                "identyfikatory-0-wartosc": "abc",
            },
        ),
    )
    assert res.status_code == 200
    autor.refresh_from_db()
    assert autor.biogram == "tekst"
    # Wyłącznie wersja początkowa, bez wersji nieudanego zapisu.
    assert Version.objects.get_for_object(autor).count() == 1


def test_zapis_zdjecia(admin_client, settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    buf = io.BytesIO()
    Image.new("RGB", (600, 300)).save(buf, format="PNG")
    buf.seek(0)
    buf.name = "foto.png"
    autor = _autor()
    admin_client.post(reverse(ZMIANA, args=[autor.pk]), _dane(zdjecie=buf))
    autor.refresh_from_db()
    assert Image.open(autor.zdjecie.path).size == (
        ROZMIAR_ZDJECIA_AUTORA,
        ROZMIAR_ZDJECIA_AUTORA,
    )


def test_historia_prowadzi_do_historii_autora(admin_client):
    autor = _autor()
    res = admin_client.get(reverse("admin:bpp_profilautora_history", args=[autor.pk]))
    assert res.url == reverse("admin:bpp_autor_history", args=[autor.pk])


def test_bez_dodawania_i_usuwania(admin_client):
    autor = _autor()
    for nazwa, args in (("add", []), ("delete", [autor.pk])):
        url = reverse(f"admin:bpp_profilautora_{nazwa}", args=args)
        assert admin_client.get(url).status_code == 403


def test_uprawnienia_jak_do_autora(client, django_user_model):
    user = django_user_model.objects.create_user(
        username="red", password="x", is_staff=True
    )
    client.force_login(user)
    autor = _autor()
    urls = [reverse(LISTA), reverse(ZMIANA, args=[autor.pk])]
    assert [client.get(u).status_code for u in urls] == [403, 403]
    assert client.post(urls[1], _dane(biogram="<p>x</p>")).status_code == 403
    user.groups.add(Group.objects.get(name="indeks autorów"))
    assert [client.get(u).status_code for u in urls] == [200, 200]


def test_redaktor_nie_widzi_autora_obcej_uczelni(client, django_user_model, uczelnia):
    user = django_user_model.objects.create_user(
        username="red", password="x", is_staff=True
    )
    user.groups.add(Group.objects.get(name="indeks autorów"))
    obca = baker.make(Uczelnia)
    jednostka = baker.make("bpp.Jednostka", uczelnia=obca)
    autor = _autor()
    baker.make("bpp.Autor_Jednostka", autor=autor, jednostka=jednostka)
    client.force_login(user)

    request = RequestFactory().get("/")
    request.user = user
    admin_obj = site.get_model_admin(ProfilAutora)
    assert isinstance(admin_obj, ProfilAutoraAdmin)
    request._uczelnia = uczelnia
    assert autor not in admin_obj.get_queryset(request)
    request._uczelnia = obca
    assert autor in admin_obj.get_queryset(request)


@pytest.mark.parametrize("formularz", [AutorForm, ProfilAutoraForm])
def test_oba_formularze_maja_edytor(formularz):
    assert isinstance(formularz.base_fields["biogram"], BiogramAdminField)
    assert "biogram_format" not in formularz.base_fields


def test_admin_autora_ma_edytor(admin_client):
    autor = _autor(biogram="<p><strong>gruby</strong></p>")
    tresc = admin_client.get(
        reverse("admin:bpp_autor_change", args=[autor.pk])
    ).content.decode()
    assert "data-mce-conf" in tresc
    assert "&lt;strong&gt;gruby&lt;/strong&gt;" in tresc


def _dwukolorowe():
    """400x200: lewa połowa czerwona, prawa niebieska."""
    obraz = Image.new("RGB", (400, 200), (255, 0, 0))
    obraz.paste((0, 0, 255), (200, 0, 400, 200))
    buf = io.BytesIO()
    obraz.save(buf, format="PNG")
    buf.seek(0)
    buf.name = "foto.png"
    return buf


@pytest.mark.parametrize("kadr, niebieski", [("0,0,200,0", 0), ("200,0,200,0", 1)])
def test_zapis_z_kadrem(admin_client, settings, tmp_path, kadr, niebieski):
    settings.MEDIA_ROOT = str(tmp_path)
    autor = _autor()
    admin_client.post(
        reverse(ZMIANA, args=[autor.pk]),
        _dane(zdjecie=_dwukolorowe(), **{"zdjecie-kadr": kadr}),
    )
    autor.refresh_from_db()
    with Image.open(autor.zdjecie.path) as obraz:
        r, _g, b = obraz.convert("RGB").getpixel((200, 200))
    assert (b > r) is bool(niebieski)


def test_zly_kadr_to_blad_formularza(admin_client, settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    autor = _autor()
    res = admin_client.post(
        reverse(ZMIANA, args=[autor.pk]),
        _dane(zdjecie=_dwukolorowe(), **{"zdjecie-kadr": "900,0,200,0"}),
    )
    assert res.status_code == 200
    assert "kadr nie pasuje" in res.content.decode()
    autor.refresh_from_db()
    assert not autor.zdjecie


@pytest.mark.parametrize(
    "nazwa", ["admin:bpp_autor_change", "admin:bpp_profilautora_change"]
)
def test_formularz_ma_edytor_kadru(admin_client, nazwa):
    autor = _autor(zdjecie="autor_zdjecia/a.webp")
    tresc = admin_client.get(reverse(nazwa, args=[autor.pk])).content.decode()
    # Dokładnie jedno pole kadru — drugie nadpisałoby wybór pustą wartością.
    assert tresc.count('name="zdjecie-kadr"') == 1
    assert "data-kadrowanie-scena" in tresc
    adres = reverse("bpp:oryginal-zdjecia-autora", args=[autor.pk])
    assert f'data-adres="{adres}"' in tresc
    assert "bpp/js/kadrowanie-zdjecia" in tresc and 'type="module"' in tresc
