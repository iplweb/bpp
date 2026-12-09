"""FD#667: numery telefonów — autora, autora w jednostce i ogólny jednostki.

Telefon autora i telefon autora w jednostce to dane osobowe: ich widoczność
na podstronie autora ustawia opcja uczelni „Pokazuj numery telefonów
autorów” (domyślnie tylko dla zalogowanych). Telefon jednostki widać zawsze.
"""

from datetime import date, timedelta

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse
from model_bakery import baker
from rest_framework.test import APIClient

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.models import Autor, Autor_Jednostka
from bpp.models.fields import OpcjaWyswietlaniaField

pytestmark = pytest.mark.django_db

TELEFON_AUTORA = "+48 81 448 60 01"
TELEFON_W_JEDNOSTCE = "81 448 60 02 wew. 12"
TELEFON_JEDNOSTKI = "81 448 60 00"


def _autor_w_jednostce(jednostka, **kw):
    autor = baker.make(
        Autor, nazwisko="Telefoniczny", imiona="Jan", telefon=TELEFON_AUTORA
    )
    Autor_Jednostka.objects.create(
        autor=autor,
        jednostka=jednostka,
        rozpoczal_prace=date(2020, 1, 1),
        telefon=TELEFON_W_JEDNOSTCE,
        **kw,
    )
    return autor


def _strona_autora(client, autor):
    res = client.get(reverse("bpp:browse_autor", args=(autor.slug,)))
    assert res.status_code == 200
    return res.content.decode()


def _ustaw_widocznosc(uczelnia, wartosc):
    uczelnia.pokazuj_telefony = wartosc
    uczelnia.save(update_fields=["pokazuj_telefony"])


def test_domyslnie_telefony_tylko_dla_zalogowanych(uczelnia):
    assert uczelnia.pokazuj_telefony == OpcjaWyswietlaniaField.POKAZUJ_ZALOGOWANYM


def test_strona_autora_zawsze_pokazuje_telefony(client, uczelnia, jednostka):
    _ustaw_widocznosc(uczelnia, OpcjaWyswietlaniaField.POKAZUJ_ZAWSZE)
    autor = _autor_w_jednostce(jednostka)

    tresc = _strona_autora(client, autor)

    assert TELEFON_AUTORA in tresc
    assert TELEFON_W_JEDNOSTCE in tresc
    assert f"Telefon w jednostce {jednostka.nazwa}" in tresc


def test_strona_autora_tylko_zalogowani(
    client, uczelnia, jednostka, normal_django_user
):
    _ustaw_widocznosc(uczelnia, OpcjaWyswietlaniaField.POKAZUJ_ZALOGOWANYM)
    autor = _autor_w_jednostce(jednostka)

    tresc = _strona_autora(client, autor)
    assert TELEFON_AUTORA not in tresc
    assert TELEFON_W_JEDNOSTCE not in tresc

    # Zwykły zalogowany użytkownik (bez grupy raportów) też widzi numery.
    client.force_login(normal_django_user)
    tresc = _strona_autora(client, autor)
    assert TELEFON_AUTORA in tresc
    assert TELEFON_W_JEDNOSTCE in tresc


def test_strona_autora_nigdy(client, uczelnia, jednostka, admin_user):
    _ustaw_widocznosc(uczelnia, OpcjaWyswietlaniaField.POKAZUJ_NIGDY)
    autor = _autor_w_jednostce(jednostka)
    client.force_login(admin_user)

    tresc = _strona_autora(client, autor)

    assert TELEFON_AUTORA not in tresc
    assert TELEFON_W_JEDNOSTCE not in tresc


def test_strona_autora_bez_telefonow_bez_sekcji(client, uczelnia, jednostka):
    _ustaw_widocznosc(uczelnia, OpcjaWyswietlaniaField.POKAZUJ_ZAWSZE)
    autor = baker.make(Autor, nazwisko="Bez", imiona="Telefonu")
    Autor_Jednostka.objects.create(
        autor=autor, jednostka=jednostka, rozpoczal_prace=date(2020, 1, 1)
    )

    tresc = _strona_autora(client, autor)

    assert "autor-page__kontakt" not in tresc


def test_telefon_z_zakonczonego_zatrudnienia_niewidoczny(client, uczelnia, jednostka):
    _ustaw_widocznosc(uczelnia, OpcjaWyswietlaniaField.POKAZUJ_ZAWSZE)
    autor = _autor_w_jednostce(
        jednostka, zakonczyl_prace=date.today() - timedelta(days=1)
    )

    assert list(autor.telefony_w_jednostkach(uczelnia)) == []
    assert TELEFON_W_JEDNOSTCE not in _strona_autora(client, autor)


def test_strona_jednostki_pokazuje_telefon(client, uczelnia, jednostka):
    jednostka.telefon = TELEFON_JEDNOSTKI
    jednostka.save(update_fields=["telefon"])
    # Ogólny telefon jednostki nie jest daną osobową — widać go nawet przy
    # wyłączonych telefonach autorów.
    _ustaw_widocznosc(uczelnia, OpcjaWyswietlaniaField.POKAZUJ_NIGDY)

    res = client.get(reverse("bpp:browse_jednostka", args=(jednostka.slug,)))

    assert res.status_code == 200
    assert TELEFON_JEDNOSTKI in res.content.decode()


def test_autor_zapisuje_telefon_w_moim_profilu(client, django_user_model):
    autor = baker.make(Autor)
    user = django_user_model.objects.create_user(username="autor-tel")
    user.autor = autor
    user.autor_potwierdzony = True
    user.save(update_fields=["autor", "autor_potwierdzony"])
    client.force_login(user)

    formularz = client.get(reverse("bpp:profil-edycja")).content.decode()
    assert 'name="telefon"' in formularz

    res = client.post(
        reverse("bpp:profil-edycja"), {"telefon": TELEFON_AUTORA, "zapisz": "kontakt"}
    )

    assert res.status_code == 302
    assert res.url.endswith("#kontakt")
    autor.refresh_from_db()
    assert autor.telefon == TELEFON_AUTORA


@pytest.mark.parametrize(
    "url",
    [
        "admin:bpp_autor_change",
        "admin:bpp_profilautora_change",
    ],
)
def test_admin_autora_ma_pole_telefonu(admin_client, url, jednostka):
    autor = _autor_w_jednostce(jednostka)

    tresc = admin_client.get(reverse(url, args=(autor.pk,))).content.decode()

    assert 'name="telefon"' in tresc
    if url == "admin:bpp_autor_change":
        # Telefon w jednostce — w wierszu powiązania autor + jednostka.
        assert 'name="autor_jednostka_set-0-telefon"' in tresc


def test_admin_jednostki_ma_pola_telefonu(admin_client, jednostka):
    _autor_w_jednostce(jednostka)

    tresc = admin_client.get(
        reverse("admin:bpp_jednostka_change", args=(jednostka.pk,))
    ).content.decode()

    assert 'name="telefon"' in tresc
    assert 'name="autor_jednostka_set-0-telefon"' in tresc


def test_admin_uczelni_ma_opcje_widocznosci(admin_client, uczelnia):
    tresc = admin_client.get(
        reverse("admin:bpp_uczelnia_change", args=(uczelnia.pk,))
    ).content.decode()

    assert 'name="pokazuj_telefony"' in tresc


def test_api_telefon_tylko_dla_redakcji(jednostka):
    autor = _autor_w_jednostce(jednostka)
    url = reverse("api_v1:autor-detail", args=(autor.pk,))

    anonim = APIClient().get(url).json()
    assert "telefon" not in anonim
    assert TELEFON_AUTORA not in str(anonim)

    redaktor = baker.make("bpp.BppUser", is_staff=False, is_superuser=False)
    grupa, _ = Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)
    redaktor.groups.add(grupa)
    klient = APIClient()
    klient.force_authenticate(user=redaktor)

    assert klient.get(url).json()["telefon"] == TELEFON_AUTORA
