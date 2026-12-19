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

from bpp.models import Autor, Identyfikator_Autora, Typ_Identyfikatora_Autora

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.usefixtures("typy_identyfikatorow_autora"),
]


def _scopus():
    return Typ_Identyfikatora_Autora.objects.get(nazwa="Scopus Author ID")


def _pole_scopus():
    """Pole „Scopus Author ID” w formularzu (typ ze słownika, FD#708)."""
    return f"identyfikator_{_scopus().pk}"


def _scopus_autora(autor):
    return (
        Identyfikator_Autora.objects.filter(autor=autor, typ=_scopus())
        .values_list("wartosc", flat=True)
        .first()
    )


def _user_z_autorem(django_user_model):
    autor = baker.make(Autor)
    user = django_user_model.objects.create_user(
        username="autor-user", password="x", email="a@example.com"
    )
    user.autor = autor
    user.autor_potwierdzony = True
    user.save(update_fields=["autor", "autor_potwierdzony"])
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
        {"zdjecie-kadr": kadr, **dane},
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


def test_formularz_zawiera_edytor_kadru(client, django_user_model):
    user, _autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    tresc = client.get(reverse("bpp:profil-edycja")).content.decode()
    assert 'name="zdjecie-kadr"' in tresc
    assert 'data-plik="id_zdjecie"' in tresc
    assert "bpp/js/kadrowanie-zdjecia" in tresc


def test_jeden_zapis_obejmuje_wszystkie_czesci(
    client, django_user_model, settings, tmp_path
):
    """Przycisk pod biogramem zapisuje też zdjęcie i profile."""
    settings.MEDIA_ROOT = tmp_path
    user, autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    resp = client.post(
        reverse("bpp:profil-edycja"),
        {
            "zapisz": "biogram",
            "zdjecie": _png_dwukolorowy(),
            "zdjecie-kadr": "",
            "biogram": "<p>Nowy</p>",
            _pole_scopus(): "7004212771",
        },
    )
    assert resp.url == reverse("bpp:profil-edycja") + "#biogram"
    autor.refresh_from_db()
    assert autor.zdjecie
    assert autor.biogram == "<p>Nowy</p>"
    assert _scopus_autora(autor) == "7004212771"


def test_pola_nieobecne_w_wyslanych_danych_zostaja(
    client, django_user_model, settings, tmp_path
):
    """Strona otwarta przed wdrożeniem wysyła tylko jedną część."""
    settings.MEDIA_ROOT = tmp_path
    user, autor = _user_z_autorem(django_user_model)
    Autor.objects.filter(pk=autor.pk).update(biogram="Zostaje")
    Identyfikator_Autora.objects.create(
        autor=autor, typ=_scopus(), wartosc="7004212771"
    )
    client.force_login(user)
    assert _wyslij_zdjecie(client, zdjecie=_png_dwukolorowy(), kadr="").status_code
    autor.refresh_from_db()
    assert autor.zdjecie
    assert autor.biogram == "Zostaje"
    assert _scopus_autora(autor) == "7004212771"


@pytest.mark.parametrize(
    "zapisz,kotwica",
    [
        ("biogram", "biogram"),
        ("profile", "profile"),
        ("x", "zdjecie"),
        (None, "zdjecie"),
    ],
)
def test_po_zapisie_potwierdzenie_przy_przycisku_tylko_raz(
    client, django_user_model, zapisz, kotwica
):
    user, _autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    url = reverse("bpp:profil-edycja")
    dane = {"biogram": "B"} | ({"zapisz": zapisz} if zapisz else {})
    assert client.post(url, dane).url == f"{url}#{kotwica}"

    resp = client.get(url)
    assert resp.context["zapisano"] == kotwica
    assert resp.content.decode().count("Zapisano.") == 1
    assert "Zapisano." not in client.get(url).content.decode()


def test_zapis_przez_fetch(client, django_user_model):
    user, autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    url = reverse("bpp:profil-edycja")
    naglowki = {"X-Requested-With": "XMLHttpRequest"}

    pole = _pole_scopus()
    resp = client.post(url, {pole: "abc"}, headers=naglowki)
    assert resp.status_code == 422
    dane = resp.json()
    assert list(dane["pola"]) == [pole]
    assert "Sam ciąg cyfr" in dane["pola"][pole][0]
    assert "Nie zapisano zmian" in dane["podsumowanie"]

    resp = client.post(url, {"zapisz": "profile", pole: "7004212771"}, headers=naglowki)
    assert resp.json() == {"adres": f"{url}#profile"}
    assert _scopus_autora(autor) == "7004212771"


def test_podglad_pokazuje_zmiany_i_nic_nie_zapisuje(
    client, django_user_model, uczelnia
):
    user, autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    resp = client.post(
        reverse("bpp:profil-podglad"),
        {"zdjecie": _png_dwukolorowy(), "zdjecie-kadr": ""},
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
        {"biogram": "<p>Nowy <strong>tekst</strong></p>"},
    )
    assert "Nowy <strong>tekst</strong>" in resp.content.decode()
    autor.refresh_from_db()
    assert autor.biogram == ""


def test_podglad_z_bledem_pokazuje_zapisany_stan(client, django_user_model, uczelnia):
    user, _autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    resp = client.post(reverse("bpp:profil-podglad"), {_pole_scopus(): "abc"})
    tresc = resp.content.decode()
    assert resp.status_code == 200
    assert "zawierają błędy" in tresc
    assert "Scopus Author ID: identyfikator ma niepoprawny format" in tresc


def test_podglad_get_i_dostep(client, django_user_model, uczelnia):
    url = reverse("bpp:profil-podglad")
    assert client.get(url).status_code == 302
    user, autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    assert "To jest podgląd Twojej strony" in client.get(url).content.decode()
    # Zwykła strona autora bez notatki.
    strona = client.get(reverse("bpp:browse_autor", args=(autor.pk,)))
    assert "To jest podgląd" not in strona.content.decode()


def test_bledy_nad_formularzem_i_przy_polu(client, django_user_model):
    user, _autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    resp = client.post(
        reverse("bpp:profil-edycja"),
        {_pole_scopus(): "abc"},
    )
    tresc = resp.content.decode()
    assert tresc.count("Nie zapisano zmian") == 1
    # Raz na liście nad formularzem, raz pod polem.
    assert tresc.count("identyfikator ma niepoprawny format") >= 2
    assert tresc.index("Nie zapisano zmian") < tresc.index('id="zdjecie"')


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
