"""FD#664: tytuł sekcji „Biogram” na stronie autora do wyboru.

Autor (strona „Mój profil autora”) i redaktor (admin autora, moduł
redagowania „Profile autorów”) mogą wybrać gotowy nagłówek z listy albo
wpisać własny. Puste pole oznacza „Biogram”.
"""

import re

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor
from bpp.tests.test_profil.test_admin_profil_autora import _dane
from bpp.tests.test_profil.test_historia_zmian import _dane_formularza_admina
from bpp.util.biogram import PODPOWIEDZI_TYTULU_BIOGRAMU

pytestmark = pytest.mark.django_db


def _naglowek_biogramu(client, autor):
    tresc = client.get(autor.get_absolute_url()).content.decode()
    m = re.search(
        r'autor-page__biogram-sekcja">\s*<h3><i class="[^"]*"></i>\s*(.*?)</h3>',
        tresc,
    )
    assert m, "brak sekcji biogramu na stronie autora"
    return m.group(1).strip()


@pytest.mark.parametrize("tytul", ["", "   "])
def test_domyslny_tytul_to_biogram(client, tytul):
    autor = baker.make(Autor, biogram="<p>Bio</p>", biogram_tytul=tytul)
    assert _naglowek_biogramu(client, autor) == "Biogram"


@pytest.mark.parametrize(
    "tytul", ["O mnie", "Nota biograficzna", "Zainteresowania naukowe"]
)
def test_tytul_wybrany_z_listy(client, tytul):
    autor = baker.make(Autor, biogram="<p>Bio</p>", biogram_tytul=tytul)
    assert _naglowek_biogramu(client, autor) == tytul


def test_tytul_wlasny_jest_escapowany(client):
    autor = baker.make(
        Autor, biogram="<p>Bio</p>", biogram_tytul="Kim jestem <b>naprawdę</b>"
    )
    assert _naglowek_biogramu(client, autor) == (
        "Kim jestem &lt;b&gt;naprawdę&lt;/b&gt;"
    )


def test_bez_biogramu_nie_ma_naglowka(client):
    autor = baker.make(Autor, biogram="", biogram_tytul="O mnie")
    tresc = client.get(autor.get_absolute_url()).content.decode()
    assert "autor-page__biogram-sekcja" not in tresc


def _zaloguj_autora(client, django_user_model, autor):
    user = django_user_model.objects.create_user(username="autor-fd664")
    user.autor = autor
    user.autor_potwierdzony = True
    user.save(update_fields=["autor", "autor_potwierdzony"])
    client.force_login(user)


def test_formularz_profilu_podpowiada_tytuly(client, django_user_model):
    autor = baker.make(Autor)
    _zaloguj_autora(client, django_user_model, autor)
    tresc = client.get(reverse("bpp:profil-edycja")).content.decode()
    assert 'name="biogram_tytul"' in tresc
    assert 'list="id_biogram_tytul_podpowiedzi"' in tresc
    assert '<datalist id="id_biogram_tytul_podpowiedzi">' in tresc
    for podpowiedz in PODPOWIEDZI_TYTULU_BIOGRAMU:
        assert f'<option value="{podpowiedz}">' in tresc


@pytest.mark.parametrize("tytul", ["O mnie", "Moja droga naukowa"])
def test_zapis_tytulu_z_formularza_profilu(client, django_user_model, tytul):
    autor = baker.make(Autor, biogram="<p>Bio</p>")
    _zaloguj_autora(client, django_user_model, autor)
    resp = client.post(
        reverse("bpp:profil-edycja"),
        {"biogram": "<p>Bio</p>", "biogram_tytul": tytul},
    )
    assert resp.status_code == 302
    autor.refresh_from_db()
    assert autor.biogram_tytul == tytul
    assert _naglowek_biogramu(client, autor) == tytul


def test_zapis_tytulu_w_module_redagowania(admin_client):
    autor = baker.make(Autor, nazwisko="Kowalska", imiona="Ewa")
    resp = admin_client.post(
        reverse("admin:bpp_profilautora_change", args=[autor.pk]),
        _dane(biogram="<p>Bio</p>", biogram_tytul="Nota biograficzna"),
    )
    assert resp.status_code == 302
    autor.refresh_from_db()
    assert autor.biogram_tytul == "Nota biograficzna"


def test_zapis_tytulu_w_adminie_autora(admin_client):
    autor = baker.make(Autor, nazwisko="Kowalska", imiona="Ewa")
    url = reverse("admin:bpp_autor_change", args=[autor.pk])
    resp = admin_client.get(url)
    assert '<datalist id="id_biogram_tytul_podpowiedzi">' in resp.content.decode()
    dane = _dane_formularza_admina(resp)
    dane["biogram_tytul"] = "Zainteresowania naukowe"
    resp = admin_client.post(url, dane)
    assert resp.status_code == 302, resp.context["adminform"].form.errors
    autor.refresh_from_db()
    assert autor.biogram_tytul == "Zainteresowania naukowe"
