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

    res = client.post(reverse("remove_from_results", kwargs={"pk": _pk(tajna)}))
    assert res.status_code == 404
    assert client.session.get(MULTISEEK_SESSION_KEY_REMOVED, []) == []

    res = client.post(reverse("remove_from_results", kwargs={"pk": _pk(jawna)}))
    assert res.status_code == 200
    assert [tuple(x) for x in client.session[MULTISEEK_SESSION_KEY_REMOVED]] == [
        tuple(jawna.pk)
    ]


@pytest.mark.django_db
def test_zalogowany_widzi_ukryty_rekord_w_panelu(admin_client, ukryty_i_jawny):
    tajna, _jawna = ukryty_i_jawny
    res = admin_client.post(reverse("remove_from_results", kwargs={"pk": _pk(tajna)}))
    assert res.status_code == 200

    res = admin_client.get(reverse("multiseek:results"))

    assert "Praca tajna XYZ" in res.content.decode()


@pytest.mark.django_db
def test_nieprawidlowe_wpisy_w_sesji_pominiete(client, ukryty_i_jawny):
    """Liczba (zapis dawnej trasy biblioteki ``remove-from-results/<int>``)
    albo inne śmieci w sesji nie wywracają wyników ani wydruku usuniętych."""
    _tajna, jawna = ukryty_i_jawny
    session = client.session
    session[MULTISEEK_SESSION_KEY_REMOVED] = [5, "x", [1], [1, 2, 3], list(jawna.pk)]
    session.save()

    res = client.get(reverse("multiseek:results"))
    assert res.status_code == 200
    assert "Praca jawna XYZ" in res.content.decode()
    assert [tuple(x) for x in client.session[MULTISEEK_SESSION_KEY_REMOVED]] == [
        tuple(jawna.pk)
    ]

    res = client.get(reverse("multiseek:results") + "?print-removed=1")
    assert res.status_code == 200
    assert "Praca jawna XYZ" in res.content.decode()


@pytest.mark.parametrize("pk", ["5", "abc", "1_2_3", "a_b"])
@pytest.mark.django_db
def test_trasa_usuwania_przyjmuje_tylko_pare_identyfikatorow(client, uczelnia, pk):
    """Adres ``remove-from-results/<liczba>`` obsługuje BPP (nie biblioteka),
    więc do sesji nie trafia pojedyncza liczba; błędny identyfikator → 404."""
    for nazwa in ("remove_from_results", "remove_from_removed_results"):
        res = client.post(f"/multiseek/{nazwa.replace('_', '-')}/{pk}")
        assert res.status_code == 404, (nazwa, pk)
    assert client.session.get(MULTISEEK_SESSION_KEY_REMOVED, []) == []
