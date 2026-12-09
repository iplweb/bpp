"""Okno „Moje wartości domyślne": nazwa formularza w adresie nie może
prowadzić do importu dowolnego modułu. Widok przyjmuje tylko formularze
zarejestrowane w ``FormRepresentation`` i tylko od zalogowanych."""

import pytest
from django.urls import reverse
from formdefaults.models import FormRepresentation

# Moduł bez skutków ubocznych przy imporcie; liczy się, czy w ogóle był import.
NIEZNANY = "json.tool.x"


@pytest.fixture
def import_spy(mocker):
    import importlib

    return mocker.spy(importlib, "import_module")


def _importowane(spy):
    return [c.args[0] for c in spy.call_args_list]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "widok", ["formdefaults:user-edit", "formdefaults:system-edit"]
)
def test_formdefaults_anonim_nie_importuje_modulu(client, import_spy, widok):
    res = client.get(reverse(widok, args=[NIEZNANY]))

    assert res.status_code == 302
    assert "/login" in res["Location"]
    assert "json.tool" not in _importowane(import_spy)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "widok", ["formdefaults:user-edit", "formdefaults:system-edit"]
)
def test_formdefaults_nieznany_formularz_404_bez_importu(
    admin_client, import_spy, widok
):
    res = admin_client.get(reverse(widok, args=[NIEZNANY]))

    assert res.status_code == 404
    assert "json.tool" not in _importowane(import_spy)


@pytest.mark.django_db
def test_formdefaults_znany_formularz_nadal_dziala(admin_client):
    full_name = "raport_slotow.forms.autor.AutorRaportSlotowForm"
    FormRepresentation.objects.get_or_create(
        full_name=full_name, defaults={"label": "x"}
    )

    res = admin_client.get(reverse("formdefaults:user-edit", args=[full_name]))

    assert res.status_code == 200
