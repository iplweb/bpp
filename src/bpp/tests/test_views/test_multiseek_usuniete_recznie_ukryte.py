"""Panel „usunięte ręcznie” w wyszukiwarce nie odsłania opisów rekordów
o statusie ukrytym w wyszukiwarce przed oglądającym."""

import pytest
from django.urls import reverse
from model_bakery import baker
from multiseek.views import MULTISEEK_SESSION_KEY_REMOVED

from bpp.models import Status_Korekty, Ukryj_Status_Korekty
from bpp.models.cache import Rekord
from bpp.tests.util import any_ciagle


@pytest.fixture
def ukryty_i_jawny(uczelnia, denorms):
    ukryty = baker.make(Status_Korekty, nazwa="ukryty-wyszukiwarka-test")
    Ukryj_Status_Korekty.objects.create(
        uczelnia=uczelnia, status_korekty=ukryty, multiwyszukiwarka=True
    )
    tajna = any_ciagle(tytul_oryginalny="Praca tajna XYZ", status_korekty=ukryty)
    jawna = any_ciagle(tytul_oryginalny="Praca jawna XYZ")
    denorms.flush()
    return Rekord.objects.get_original(tajna), Rekord.objects.get_original(jawna)


def _pk(rekord):
    return "_".join(str(x) for x in rekord.pk)


@pytest.mark.django_db
def test_panel_usunietych_nie_pokazuje_ukrytego_rekordu(client, ukryty_i_jawny):
    tajna, jawna = ukryty_i_jawny
    session = client.session
    session[MULTISEEK_SESSION_KEY_REMOVED] = [list(tajna.pk), list(jawna.pk)]
    session.save()

    res = client.get(reverse("multiseek:results"))

    assert res.status_code == 200
    tresc = res.content.decode()
    assert "Praca jawna XYZ" in tresc
    assert "Praca tajna XYZ" not in tresc


@pytest.mark.django_db
def test_nie_mozna_dodac_ukrytego_rekordu_do_usunietych(client, ukryty_i_jawny):
    tajna, jawna = ukryty_i_jawny

    res = client.get(reverse("remove_from_results", kwargs={"pk": _pk(tajna)}))
    assert res.status_code == 404
    assert client.session.get(MULTISEEK_SESSION_KEY_REMOVED, []) == []

    res = client.get(reverse("remove_from_results", kwargs={"pk": _pk(jawna)}))
    assert res.status_code == 200
    assert [tuple(x) for x in client.session[MULTISEEK_SESSION_KEY_REMOVED]] == [
        tuple(jawna.pk)
    ]


@pytest.mark.django_db
def test_zalogowany_widzi_ukryty_rekord_w_panelu(admin_client, ukryty_i_jawny):
    tajna, _jawna = ukryty_i_jawny
    res = admin_client.get(reverse("remove_from_results", kwargs={"pk": _pk(tajna)}))
    assert res.status_code == 200

    res = admin_client.get(reverse("multiseek:results"))

    assert "Praca tajna XYZ" in res.content.decode()
