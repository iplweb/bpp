"""„Utwórz «…»” wysłane dwa razy naraz (podwójne kliknięcie): słowniki
z unikalnym polem nie kończą się błędem 500."""

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from django.db import IntegrityError, connection
from django.db.models.signals import pre_save
from django.test import Client
from django.urls import reverse

from bpp.models import Wydawca
from bpp.models.seria_wydawnicza import Seria_Wydawnicza
from bpp.models.zrodlo import Rodzaj_Zrodla, Zrodlo
from bpp.views.autocomplete.base import utworz_lub_istniejacy

NAZWA = "Wydawnictwo klikane dwa razy"

SLOWNIKI = [
    ("bpp:wydawca-autocomplete", Wydawca),
    ("bpp:seria-wydawnicza-autocomplete", Seria_Wydawnicza),
    ("bpp:admin-zrodlo-autocomplete", Zrodlo),
]


def _post(user, url_name, text=NAZWA):
    client = Client(raise_request_exception=False)
    client.force_login(user)
    return client.post(reverse(url_name), {"text": text})


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("url_name,model", SLOWNIKI)
def test_dwa_rownolegle_utworz_jeden_rekord(admin_user, mocker, url_name, model):
    from autoslug import utils

    Rodzaj_Zrodla.objects.get_or_create(nazwa="periodyk")
    # Oba żądania stoją w ``save()``, zanim którekolwiek zapisze wiersz.
    bariera = threading.Barrier(2, timeout=30)

    def czekaj(**kwargs):
        bariera.wait()

    # Źródło ma unikalny tylko slug: oba muszą go wybrać przed zapisem.
    oryginalna = utils.generate_unique_slug

    def slug_z_bariera(*args, **kw):
        slug = oryginalna(*args, **kw)
        bariera.wait()
        return slug

    mocker.patch("autoslug.utils.generate_unique_slug", side_effect=slug_z_bariera)

    def zadanie(_):
        try:
            return _post(admin_user, url_name)
        finally:
            connection.close()

    pre_save.connect(czekaj, sender=model, weak=False)
    try:
        with ThreadPoolExecutor(2) as pula:
            odp = list(pula.map(zadanie, range(2)))
    finally:
        pre_save.disconnect(czekaj, sender=model)

    assert [o.status_code for o in odp] == [200, 200]
    rekord = model.objects.get(nazwa=NAZWA)
    assert {o.json()["id"] for o in odp} == {str(rekord.pk)}


@pytest.mark.django_db
def test_wydawca_drugie_utworz_po_pierwszym(admin_user):
    pierwsza = _post(admin_user, "bpp:wydawca-autocomplete")
    druga = _post(admin_user, "bpp:wydawca-autocomplete")

    assert druga.status_code == 200
    assert druga.json() == pierwsza.json()
    assert Wydawca.objects.filter(nazwa=NAZWA).count() == 1


@pytest.mark.django_db
def test_wydawca_w_koszu_komunikat(admin_user):
    Wydawca.objects.create(nazwa=NAZWA).delete()

    odp = _post(admin_user, "bpp:wydawca-autocomplete")

    assert odp.status_code == 200
    assert "koszu" in odp.json()["error"]


@pytest.mark.django_db
def test_inny_integrity_error_leci_dalej():
    Wydawca.objects.create(nazwa=NAZWA)
    with pytest.raises(IntegrityError):
        utworz_lub_istniejacy(Wydawca, NAZWA, ("inny_constraint",))


@pytest.mark.django_db
def test_podobna_nazwa_ten_sam_slug_komunikat(mocker):
    """Równoległe żądanie zajęło slug, ale nazwą o innej pisowni."""
    Wydawca.objects.create(nazwa="Nazwa A")
    mocker.patch("autoslug.utils.generate_unique_slug", return_value="Nazwa-A")

    odp = utworz_lub_istniejacy(Wydawca, "Nazwa a", ("bpp_wydawca_slug_966f7806_uniq",))

    assert odp.status_code == 200
    assert b"error" in odp.content
