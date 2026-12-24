"""Przechowywanie oryginału zdjęcia autora i późniejsza zmiana kadru."""

import io

import pytest
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from model_bakery import baker
from PIL import Image

from bpp.models import Autor, OryginalZdjeciaAutora
from bpp.util.obrazy import MAKS_BOK_ORYGINALU, Kadr, przygotuj_oryginal

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    settings.SENDFILE_ROOT = str(tmp_path)
    settings.SENDFILE_BACKEND = "django_sendfile.backends.simple"
    return tmp_path


def _obraz(szer=1200, wys=400):
    """Trzy równe pasy: czerwony, zielony, niebieski."""
    obraz = Image.new("RGB", (szer, wys), (0, 255, 0))
    obraz.paste((255, 0, 0), (0, 0, szer // 3, wys))
    obraz.paste((0, 0, 255), (szer * 2 // 3, 0, szer, wys))
    return obraz


def _plik(**kwargs):
    bufor = io.BytesIO()
    _obraz(**kwargs).save(bufor, format="PNG")
    return SimpleUploadedFile("ja.png", bufor.getvalue(), content_type="image/png")


def _kanal(autor):
    autor.refresh_from_db()
    with Image.open(autor.zdjecie) as obraz:
        assert obraz.size == (400, 400)
        piksel = obraz.getpixel((200, 200))
    return piksel.index(max(piksel))


@pytest.fixture
def autor():
    return baker.make(Autor)


@pytest.fixture
def klient_autora(client, django_user_model, autor):
    user = django_user_model.objects.create_user(username="autor", password="x")
    user.autor = autor
    user.autor_potwierdzony = True
    user.save()
    client.force_login(user)
    return client


def _wyslij(klient, kadr="", **dane):
    return klient.post(
        reverse("bpp:profil-edycja"),
        {"zdjecie-kadr": kadr, **dane},
    )


def _pliki(media):
    return sorted((media / "protected" / "autor_zdjecia_oryginaly").glob("*"))


def test_wgranie_zapisuje_oryginal_w_protected(klient_autora, autor, media):
    _wyslij(klient_autora, kadr="0,0,400,0", zdjecie=_plik())
    oryginal = OryginalZdjeciaAutora.objects.get(autor=autor)
    assert oryginal.plik.name.startswith("protected/")
    assert "ja" not in oryginal.plik.name.rsplit("/", 1)[1].removesuffix(".webp")
    assert oryginal.kadr == "0,0,400,0"
    with Image.open(oryginal.plik) as obraz:
        assert obraz.size == (1200, 400)
    assert _kanal(autor) == 0


def test_zmiana_kadru_bez_nowego_pliku(
    klient_autora, autor, media, django_capture_on_commit_callbacks
):
    _wyslij(klient_autora, kadr="0,0,400,0", zdjecie=_plik())
    przed = _pliki(media)
    with django_capture_on_commit_callbacks(execute=True):
        resp = _wyslij(klient_autora, kadr="800,0,400,0")
    assert resp.status_code == 302
    assert _kanal(autor) == 2
    oryginal = OryginalZdjeciaAutora.objects.dla_autora(autor)
    assert oryginal.kadr == "800,0,400,0"
    assert _pliki(media) == przed


def test_zdjecie_bez_oryginalu_kadruje_zapisany_kwadrat(klient_autora, autor):
    bufor = io.BytesIO()
    _obraz(400, 400).save(bufor, format="WEBP", lossless=True)
    autor.zdjecie.save("stare.webp", ContentFile(bufor.getvalue()))

    assert _wyslij(klient_autora, kadr="0,0,100,0").status_code == 302

    assert _kanal(autor) == 0
    oryginal = OryginalZdjeciaAutora.objects.dla_autora(autor)
    with Image.open(oryginal.plik) as obraz:
        assert obraz.size == (400, 400)
    # Kolejna zmiana wychodzi z pierwotnego kwadratu, nie z wycinka.
    _wyslij(klient_autora, kadr="300,0,100,0")
    assert _kanal(autor) == 2


def test_nowy_plik_usuwa_poprzedni_oryginal(
    klient_autora, autor, media, django_capture_on_commit_callbacks
):
    _wyslij(klient_autora, zdjecie=_plik())
    (stary,) = _pliki(media)
    with django_capture_on_commit_callbacks(execute=True):
        _wyslij(klient_autora, zdjecie=_plik())
    (nowy,) = _pliki(media)
    assert nowy != stary
    assert OryginalZdjeciaAutora.objects.count() == 1


def test_wyczyszczenie_zdjecia_usuwa_oryginal(
    klient_autora, autor, media, django_capture_on_commit_callbacks
):
    _wyslij(klient_autora, zdjecie=_plik())
    with django_capture_on_commit_callbacks(execute=True):
        # „Wyczyść” wygrywa z kadrem.
        _wyslij(klient_autora, kadr="0,0,400,0", **{"zdjecie-clear": "on"})
    autor.refresh_from_db()
    assert not autor.zdjecie
    assert not OryginalZdjeciaAutora.objects.exists()
    assert _pliki(media) == []


def test_kadr_bez_zadnego_zdjecia_to_blad(klient_autora, autor):
    resp = _wyslij(klient_autora, kadr="0,0,400,0")
    assert resp.status_code == 200
    assert "Wybrany kadr nie pasuje" in resp.content.decode()


def test_brak_pliku_na_dysku_to_blad_formularza(klient_autora, autor):
    Autor.objects.filter(pk=autor.pk).update(zdjecie="autor_zdjecia/nie-ma.webp")
    resp = _wyslij(klient_autora, kadr="0,0,400,0")
    assert resp.status_code == 200
    assert "Brak zapisanego pliku" in resp.content.decode()


def test_oryginal_innego_zdjecia_jest_pomijany(klient_autora, autor):
    """Np. po przywróceniu starego zdjęcia z historii wersji."""
    _wyslij(klient_autora, zdjecie=_plik())
    autor.refresh_from_db()
    assert OryginalZdjeciaAutora.objects.dla_autora(autor)
    autor.zdjecie = "autor_zdjecia/inne.webp"
    assert OryginalZdjeciaAutora.objects.dla_autora(autor) is None


def test_podglad_kadru_zapisanego_nic_nie_zapisuje(klient_autora, autor, uczelnia):
    _wyslij(klient_autora, kadr="0,0,400,0", zdjecie=_plik())
    resp = klient_autora.post(
        reverse("bpp:profil-podglad"),
        {"zdjecie-kadr": "800,0,400,0"},
    )
    assert "data:image/webp;base64," in resp.content.decode()
    assert OryginalZdjeciaAutora.objects.get().kadr == "0,0,400,0"
    assert _kanal(autor) == 0


def test_formularz_podaje_kadr_i_adres(klient_autora, autor):
    _wyslij(klient_autora, kadr="0,0,400,0", zdjecie=_plik())
    tresc = klient_autora.get(reverse("bpp:profil-edycja")).content.decode()
    assert 'data-kadr-zapisany="0,0,400,0"' in tresc
    assert reverse("bpp:oryginal-zdjecia-autora", args=[autor.pk]) in tresc


def test_dostep_do_oryginalu(klient_autora, autor, django_user_model, client):
    _wyslij(klient_autora, zdjecie=_plik())
    url = reverse("bpp:oryginal-zdjecia-autora", args=[autor.pk])
    odp = klient_autora.get(url)
    assert odp.status_code == 200
    assert odp["Content-Type"] == "image/webp"
    assert "no-store" in odp["Cache-Control"]

    klient_autora.logout()
    assert klient_autora.get(url).status_code == 302

    for staff in (False, True):  # sam is_staff bez uprawnień nie wystarcza
        obcy = django_user_model.objects.create_user(
            username=f"obcy{staff}", password="x", is_staff=staff
        )
        client.force_login(obcy)
        assert client.get(url).status_code == 404


def test_dostep_redaktora(admin_client, klient_autora, autor):
    _wyslij(klient_autora, zdjecie=_plik())
    url = reverse("bpp:oryginal-zdjecia-autora", args=[autor.pk])
    assert admin_client.get(url).status_code == 200


def test_dostep_bez_zdjecia_404(klient_autora, autor):
    url = reverse("bpp:oryginal-zdjecia-autora", args=[autor.pk])
    assert klient_autora.get(url).status_code == 404


def test_oryginal_zmniejszony_kadr_przeliczony_bez_metadanych():
    exif = Image.Exif()
    exif[0x0110] = "Aparat"
    bufor = io.BytesIO()
    _obraz(4000, 2000).save(bufor, format="JPEG", exif=exif)
    plik, kadr = przygotuj_oryginal(bufor, Kadr(2000, 0, 1000, 0))
    with Image.open(plik) as obraz:
        assert max(obraz.size) == MAKS_BOK_ORYGINALU
        assert not obraz.getexif()
    assert kadr == Kadr(1000, 0, 500, 0)


# --- FD 660: kadr portretowy (3:4) -----------------------------------------


def _rozmiar_i_kanal(autor):
    autor.refresh_from_db()
    with Image.open(autor.zdjecie) as obraz:
        szer, wys = obraz.size
        piksel = obraz.getpixel((szer // 2, wys // 2))
    return (szer, wys), piksel.index(max(piksel))


def test_wgranie_z_kadrem_portretowym(klient_autora, autor):
    # Środkowy (zielony) pas 1200x400 → portret 300x400.
    assert (
        _wyslij(klient_autora, kadr="450,0,300,400,0", zdjecie=_plik()).status_code
        == 302
    )
    assert _rozmiar_i_kanal(autor) == ((400, 533), 1)
    assert OryginalZdjeciaAutora.objects.get().kadr == "450,0,300,400,0"


def test_zmiana_kadru_kwadrat_na_portret_i_z_powrotem(klient_autora, autor):
    _wyslij(klient_autora, kadr="0,0,400,0", zdjecie=_plik())
    assert _rozmiar_i_kanal(autor) == ((400, 400), 0)
    _wyslij(klient_autora, kadr="850,0,300,400,0")
    assert _rozmiar_i_kanal(autor) == ((400, 533), 2)
    _wyslij(klient_autora, kadr="400,0,400,0")
    assert _rozmiar_i_kanal(autor) == ((400, 400), 1)
    assert OryginalZdjeciaAutora.objects.get().kadr == "400,0,400,0"


def test_formularz_podaje_kadr_portretowy_i_wybor_ksztaltu(klient_autora, autor):
    _wyslij(klient_autora, kadr="450,0,300,400,0", zdjecie=_plik())
    tresc = klient_autora.get(reverse("bpp:profil-edycja")).content.decode()
    assert 'data-kadr-zapisany="450,0,300,400,0"' in tresc
    assert 'data-kadrowanie-proporcja="portret"' in tresc
    assert 'data-kadrowanie-proporcja="kwadrat"' in tresc


def test_kadr_o_innej_proporcji_odrzucony(klient_autora, autor):
    resp = _wyslij(klient_autora, kadr="0,0,200,400,0", zdjecie=_plik())
    assert resp.status_code == 200
    assert "Wybrany kadr nie pasuje" in resp.content.decode()
    autor.refresh_from_db()
    assert not autor.zdjecie


def test_oryginal_zmniejszony_kadr_portretowy_przeliczony():
    bufor = io.BytesIO()
    _obraz(4000, 2000).save(bufor, format="PNG")
    _plik_oryginalu, kadr = przygotuj_oryginal(bufor, Kadr(2000, 0, 1200, 0, 1600))
    assert kadr == Kadr(1000, 0, 600, 0, 800)
