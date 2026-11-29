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
from bpp.views.profil_edycja import AutorProfilForm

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
    assert 'name="biogram_format"' in tresc


def test_zapis_biogramu(client, django_user_model):
    user, autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    resp = client.post(
        reverse("bpp:profil-edycja"),
        {"biogram": "Nowy biogram autora", "biogram_format": "md"},
    )
    assert resp.status_code == 302
    autor.refresh_from_db()
    assert autor.biogram == "Nowy biogram autora"


def test_podglad_renderuje_markdown_i_sanityzuje(client, django_user_model):
    user, _autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    resp = client.post(
        reverse("bpp:profil-biogram-podglad"),
        {"biogram": "**Pogrubione**<script>alert(1)</script>", "biogram_format": "md"},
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


def _dane_profilu(**kw):
    return {"biogram": "", "biogram_format": "md", **kw}


def test_bledny_formularz_daje_komunikat_i_oznacza_pole(client, django_user_model):
    user, autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    resp = client.post(
        reverse("bpp:profil-edycja"),
        _dane_profilu(url_profilu_uczelni="nie-adres"),
    )
    assert resp.status_code == 200
    komunikaty = [str(m) for m in resp.context["messages"]]
    assert any(
        "Nie zapisano" in k and "Adres profilu w portalu uczelni" in k
        for k in komunikaty
    )
    tresc = resp.content.decode()
    assert "errorlist" in tresc
    assert 'aria-invalid="true"' in tresc
    autor.refresh_from_db()
    assert autor.url_profilu_uczelni == ""


def test_podglad_profilu_pokazuje_niezapisane_i_nie_zapisuje(client, django_user_model):
    user, autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    resp = client.post(
        reverse("bpp:profil-podglad"),
        _dane_profilu(biogram="Biogram z podgladu", scopus_author_id="7004212771"),
    )
    assert resp.status_code == 200
    tresc = resp.content.decode()
    assert "zmiany nie są zapisane" in tresc
    assert "Biogram z podgladu" in tresc
    assert "authorId=7004212771" in tresc
    assert resp.headers["X-Frame-Options"] == "SAMEORIGIN"
    autor.refresh_from_db()
    assert autor.biogram == ""
    assert autor.scopus_author_id == ""


def test_podglad_profilu_pokazuje_bledy(client, django_user_model):
    user, _autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    resp = client.post(
        reverse("bpp:profil-podglad"), _dane_profilu(scopus_author_id="abc")
    )
    assert resp.status_code == 200
    assert "Scopus Author ID to sam ciąg cyfr" in resp.content.decode()


def test_podglad_profilu_get_wraca_do_edycji(client, django_user_model):
    user, _autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    resp = client.get(reverse("bpp:profil-podglad"))
    assert resp.status_code == 302
    assert resp.url == reverse("bpp:profil-edycja")


def test_podglad_profilu_anonim_na_login(client):
    resp = client.post(reverse("bpp:profil-podglad"), _dane_profilu())
    assert resp.status_code == 302
    assert "login" in resp.url


NAZWY_ADMINA = [
    "bpp:profil-edycja-autora",
    "bpp:profil-podglad-autora",
    "bpp:profil-biogram-podglad-autora",
]


def test_admin_edytuje_profil_dowolnego_autora(admin_client, admin_user):
    from reversion.models import Version

    assert admin_user.autor is None
    autor = baker.make(Autor)
    url = reverse("bpp:profil-edycja-autora", args=[autor.pk])
    tresc = admin_client.get(url).content.decode()
    assert "Edytuj profil autora" in tresc
    assert reverse("bpp:profil-podglad-autora", args=[autor.pk]) in tresc
    assert reverse("bpp:profil-wybrane-publikacje") not in tresc

    resp = admin_client.post(url, _dane_profilu(biogram="Od admina"))
    assert resp.status_code == 302
    assert resp.url == reverse("bpp:browse_autor", args=[autor.pk])
    autor.refresh_from_db()
    assert autor.biogram == "Od admina"
    wersja = Version.objects.get_for_object(autor).first()
    assert "przez administratora" in wersja.revision.comment


def test_admin_podglad_profilu_dowolnego_autora(admin_client):
    autor = baker.make(Autor)
    resp = admin_client.post(
        reverse("bpp:profil-podglad-autora", args=[autor.pk]),
        _dane_profilu(biogram="Podglad admina"),
    )
    assert "Podglad admina" in resp.content.decode()
    autor.refresh_from_db()
    assert autor.biogram == ""
    resp = admin_client.post(
        reverse("bpp:profil-biogram-podglad-autora", args=[autor.pk]),
        {"biogram": "**x**", "biogram_format": "md"},
    )
    assert "<strong>x</strong>" in resp.json()["html"]


@pytest.mark.parametrize("nazwa", NAZWY_ADMINA)
def test_nie_admin_nie_edytuje_cudzego_profilu(client, django_user_model, nazwa):
    cudzy = baker.make(Autor, biogram="Bez zmian")
    url = reverse(nazwa, args=[cudzy.pk])
    resp = client.post(url, _dane_profilu(biogram="Hakier"))
    assert resp.status_code == 302 and "login" in resp.url

    user, _autor = _user_z_autorem(django_user_model)
    user.is_staff = True
    user.save()
    client.force_login(user)
    assert client.post(url, _dane_profilu(biogram="Hakier")).status_code == 403
    cudzy.refresh_from_db()
    assert cudzy.biogram == "Bez zmian"


def test_przycisk_edycji_profilu_tylko_dla_admina(
    client, admin_client, django_user_model
):
    autor = baker.make(Autor)
    url = reverse("bpp:profil-edycja-autora", args=[autor.pk])
    strona = autor.get_absolute_url()
    assert url in admin_client.get(strona).content.decode()
    user, _autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    assert url not in client.get(strona).content.decode()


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
        {"biogram": "", "biogram_format": "md", "zdjecie-kadr": kadr, **dane},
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
    form = AutorProfilForm(
        {"biogram": "", "biogram_format": "md", "zdjecie-kadr": "0,0,200,0"},
        instance=baker.make(Autor),
    )
    assert form.is_valid(), form.errors
    assert "zdjecie" not in form.changed_data


def test_formularz_zawiera_edytor_kadru(client, django_user_model):
    user, _autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    tresc = client.get(reverse("bpp:profil-edycja")).content.decode()
    assert 'name="zdjecie-kadr"' in tresc
    assert 'data-plik="id_zdjecie"' in tresc
    assert "bpp/js/kadrowanie-zdjecia" in tresc
