"""Testy self-service edycji profilu autora (Faza 2, §3.8): biogram + zdjęcie.

Edytować może wyłącznie zalogowany użytkownik z powiązanym ``user.autor`` —
i tylko własny biogram oraz zdjęcie (układ jest globalny per-Uczelnia, poza
zasięgiem autora).
"""

import io
import json

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from model_bakery import baker
from PIL import Image

from bpp.models import Autor
from bpp.views.profil_edycja import ZdjecieForm

pytestmark = pytest.mark.django_db


def _user_z_autorem(django_user_model):
    autor = baker.make(Autor)
    user = django_user_model.objects.create_user(
        username="autor-user", password="x", email="a@example.com"
    )
    user.autor = autor
    user.save(update_fields=["autor"])
    return user, autor


def test_anonim_przekierowany_na_login(client):
    resp = client.get(reverse("bpp:profil-edycja"))
    assert resp.status_code == 302
    assert "login" in resp.url


def test_user_bez_autora_przekierowany_na_profil(client, django_user_model):
    user = django_user_model.objects.create_user(username="bez-autora", password="x")
    client.force_login(user)
    resp = client.get(reverse("bpp:profil-edycja"))
    assert resp.status_code == 302
    assert resp.url == reverse("bpp:profil-uzytkownika")


def test_user_z_autorem_widzi_formularz(client, django_user_model):
    user, _autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    resp = client.get(reverse("bpp:profil-edycja"))
    assert resp.status_code == 200
    tresc = resp.content.decode()
    assert 'name="biogram"' in tresc
    assert 'name="biogram_format"' not in tresc
    assert "data-mce-conf" in tresc


def test_zapis_biogramu(client, django_user_model):
    user, autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    resp = client.post(
        reverse("bpp:profil-edycja"),
        {
            "sekcja": "biogram",
            "biogram": "Nowy biogram autora",
        },
    )
    assert resp.status_code == 302
    autor.refresh_from_db()
    assert autor.biogram == "Nowy biogram autora"


def test_podglad_sanityzuje(client, django_user_model):
    user, _autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    resp = client.post(
        reverse("bpp:profil-biogram-podglad"),
        {"biogram": "<strong>Pogrubione</strong><script>alert(1)</script>"},
    )
    assert resp.status_code == 200
    dane = json.loads(resp.content)
    assert "<strong>Pogrubione</strong>" in dane["html"]
    assert "<script>" not in dane["html"]


def test_link_edycji_na_stronie_profilu(client, django_user_model):
    user, _autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    resp = client.get(reverse("bpp:profil-uzytkownika"))
    assert reverse("bpp:profil-edycja") in resp.content.decode()


def _png_dwukolorowy():
    """600x200: lewa trzecia czerwona, reszta niebieska."""
    obraz = Image.new("RGB", (600, 200), (0, 0, 255))
    obraz.paste((255, 0, 0), (0, 0, 200, 200))
    bufor = io.BytesIO()
    obraz.save(bufor, format="PNG")
    return SimpleUploadedFile("ja.png", bufor.getvalue(), content_type="image/png")


def _wyslij_zdjecie(client, kadr, **dane):
    return client.post(
        reverse("bpp:profil-edycja"),
        {"sekcja": "zdjecie", "zdjecie-kadr": kadr, **dane},
    )


@pytest.mark.parametrize(
    "kadr,czerwony", [("0,0,200,0", True), ("", False)], ids=["reczny", "automat"]
)
def test_zapis_zdjecia_z_opcjonalnym_kadrem(
    client, django_user_model, settings, tmp_path, kadr, czerwony
):
    settings.MEDIA_ROOT = tmp_path
    user, autor = _user_z_autorem(django_user_model)
    client.force_login(user)

    resp = _wyslij_zdjecie(client, zdjecie=_png_dwukolorowy(), kadr=kadr)

    assert resp.status_code == 302
    autor.refresh_from_db()
    with Image.open(autor.zdjecie) as obraz:
        assert obraz.size == (400, 400)
        r, _g, b = obraz.getpixel((200, 200))
    assert (r > b) is czerwony


@pytest.mark.parametrize("kadr", ["500,0,200,0", "bzdura"])
def test_bledny_kadr_nie_zapisuje_zdjecia(
    client, django_user_model, settings, tmp_path, kadr
):
    settings.MEDIA_ROOT = tmp_path
    user, autor = _user_z_autorem(django_user_model)
    client.force_login(user)

    resp = _wyslij_zdjecie(client, zdjecie=_png_dwukolorowy(), kadr=kadr)

    assert resp.status_code == 200
    assert "Wybrany kadr nie pasuje do zdjęcia" in resp.content.decode()
    autor.refresh_from_db()
    assert not autor.zdjecie


def test_sam_kadr_bez_pliku_nie_jest_zmiana():
    form = ZdjecieForm({"zdjecie-kadr": "0,0,200,0"}, instance=baker.make(Autor))
    assert form.is_valid(), form.errors
    assert "zdjecie" not in form.changed_data


def test_formularz_zawiera_edytor_kadru(client, django_user_model):
    user, _autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    tresc = client.get(reverse("bpp:profil-edycja")).content.decode()
    assert 'name="zdjecie-kadr"' in tresc
    assert 'data-plik="id_zdjecie"' in tresc
    assert "bpp/js/kadrowanie-zdjecia" in tresc


@pytest.mark.parametrize("sekcja", [None, "", "nazwisko"])
def test_nieznana_sekcja_odrzucona(client, django_user_model, sekcja):
    user, autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    dane = {"biogram": "x"}
    if sekcja is not None:
        dane["sekcja"] = sekcja
    assert client.post(reverse("bpp:profil-edycja"), dane).status_code == 400
    autor.refresh_from_db()
    assert autor.biogram == ""


def test_zapis_sekcji_nie_rusza_pozostalych(
    client, django_user_model, settings, tmp_path
):
    settings.MEDIA_ROOT = tmp_path
    user, autor = _user_z_autorem(django_user_model)
    Autor.objects.filter(pk=autor.pk).update(
        biogram="Zostaje", scopus_author_id="7004212771"
    )
    client.force_login(user)

    resp = _wyslij_zdjecie(
        client, zdjecie=_png_dwukolorowy(), kadr="", biogram="Zmiana"
    )

    assert resp.url == reverse("bpp:profil-edycja") + "#zdjecie"
    autor.refresh_from_db()
    assert autor.zdjecie
    assert autor.biogram == "Zostaje"
    assert autor.scopus_author_id == "7004212771"


def test_po_zapisie_potwierdzenie_w_sekcji_tylko_raz(client, django_user_model):
    user, _autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    url = reverse("bpp:profil-edycja")
    client.post(url, {"sekcja": "biogram", "biogram": "B"})

    resp = client.get(url)
    assert resp.context["zapisano"] == "biogram"
    assert "Zapisano." in resp.content.decode()
    assert "Zapisano." not in client.get(url).content.decode()


def test_blad_w_sekcji_nie_psuje_pozostalych(client, django_user_model):
    user, autor = _user_z_autorem(django_user_model)
    Autor.objects.filter(pk=autor.pk).update(biogram="Z bazy")
    client.force_login(user)
    resp = client.post(
        reverse("bpp:profil-edycja"),
        {"sekcja": "profile", "scopus_author_id": "abc"},
    )
    assert resp.status_code == 200
    formularze = resp.context["formularze"]
    assert formularze["profile"].errors
    assert formularze["biogram"].initial["biogram"] == "Z bazy"
    assert not formularze["biogram"].is_bound


def test_podglad_pokazuje_zmiany_i_nic_nie_zapisuje(
    client, django_user_model, uczelnia
):
    user, autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    resp = client.post(
        reverse("bpp:profil-podglad"),
        {"sekcja": "zdjecie", "zdjecie": _png_dwukolorowy(), "zdjecie-kadr": ""},
    )
    assert resp.status_code == 200
    tresc = resp.content.decode()
    assert "nie są jeszcze zapisane" in tresc
    assert "data:image/webp;base64," in tresc
    autor.refresh_from_db()
    assert not autor.zdjecie


def test_podglad_biogramu_niezapisany(client, django_user_model, uczelnia):
    user, autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    resp = client.post(
        reverse("bpp:profil-podglad"),
        {"sekcja": "biogram", "biogram": "<p>Nowy <strong>tekst</strong></p>"},
    )
    assert "Nowy <strong>tekst</strong>" in resp.content.decode()
    autor.refresh_from_db()
    assert autor.biogram == ""


def test_podglad_z_bledem_pokazuje_zapisany_stan(client, django_user_model, uczelnia):
    user, _autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    resp = client.post(
        reverse("bpp:profil-podglad"), {"sekcja": "profile", "scopus_author_id": "abc"}
    )
    tresc = resp.content.decode()
    assert resp.status_code == 200
    assert "zawierają błędy" in tresc
    assert "Scopus Author ID to sam ciąg cyfr" in tresc


def test_podglad_get_i_dostep(client, django_user_model, uczelnia):
    url = reverse("bpp:profil-podglad")
    assert client.get(url).status_code == 302
    user, autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    assert "To jest podgląd Twojej strony" in client.get(url).content.decode()
    assert client.post(url, {"sekcja": "x"}).status_code == 400
    # Zwykła strona autora bez notatki.
    strona = client.get(reverse("bpp:browse_autor", args=(autor.pk,)))
    assert "To jest podgląd" not in strona.content.decode()


def test_bledy_nad_formularzem_i_przy_polu(client, django_user_model):
    user, _autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    resp = client.post(
        reverse("bpp:profil-edycja"),
        {"sekcja": "profile", "scopus_author_id": "abc"},
    )
    tresc = resp.content.decode()
    assert tresc.count("Nie zapisano zmian") == 1
    # Raz na liście nad formularzem, raz pod polem.
    assert tresc.count("Scopus Author ID to sam ciąg cyfr") >= 2
    assert tresc.index("Nie zapisano zmian") > tresc.index('id="profile"')


def test_nie_obraz_pokazuje_blad_zdjecia(client, django_user_model):
    user, autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    plik = SimpleUploadedFile("ja.png", b"to nie obraz", content_type="image/png")
    tresc = _wyslij_zdjecie(client, zdjecie=plik, kadr="").content.decode()
    assert "Nie zapisano zmian" in tresc
    assert 'class="errorlist' in tresc
    autor.refresh_from_db()
    assert not autor.zdjecie


def test_podglad_laczy_wszystkie_czesci(client, django_user_model, uczelnia):
    user, autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    resp = client.post(
        reverse("bpp:profil-podglad"),
        {
            "sekcja": ["zdjecie", "biogram"],
            "zdjecie": _png_dwukolorowy(),
            "biogram": "<p>Nowy <strong>tekst</strong></p>",
        },
    )
    tresc = resp.content.decode()
    assert "data:image/webp;base64," in tresc
    assert "Nowy <strong>tekst</strong>" in tresc
    autor.refresh_from_db()
    assert not autor.zdjecie
    assert autor.biogram == ""


def test_przycisk_edycji_profilu_tylko_dla_admina(
    client, admin_client, django_user_model
):
    autor = baker.make(Autor)
    url = reverse("admin:bpp_profilautora_change", args=[autor.pk])
    strona = autor.get_absolute_url()
    assert url in admin_client.get(strona).content.decode()
    assert admin_client.get(url).status_code == 200
    user, _autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    assert url not in client.get(strona).content.decode()
