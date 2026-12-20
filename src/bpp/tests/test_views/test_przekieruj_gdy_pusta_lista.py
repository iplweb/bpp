"""Pusta lista importów/raportów przekierowuje na formularz nowego obiektu.

Dawniej robił to ``<script>location.href = …</script>`` w szablonie listy —
skrypt inline, który blokowałaby polityka CSP bez ``'unsafe-inline'``.
"""

import pytest
from django.urls import reverse
from model_bakery import baker

from import_list_if.models import ImportListIf
from import_list_ministerialnych.models import ImportListMinisterialnych
from import_polon.models import ImportPlikuAbsencji, ImportPlikuPolon
from import_pracownikow.models import ImportPracownikow
from raport_slotow.models.uczelnia import RaportSlotowUczelnia

LISTY = [
    pytest.param(
        "import_pracownikow:index",
        "import_pracownikow:new",
        ImportPracownikow,
        id="import_pracownikow",
    ),
    pytest.param(
        "import_list_if:index", "import_list_if:new", ImportListIf, id="import_list_if"
    ),
    pytest.param(
        "import_list_ministerialnych:index",
        "import_list_ministerialnych:utworz-import",
        ImportListMinisterialnych,
        id="import_list_ministerialnych",
    ),
    pytest.param(
        "import_polon:index",
        "import_polon:utworz-import",
        ImportPlikuPolon,
        id="import_polon",
    ),
    pytest.param(
        "import_polon:index-absencji",
        "import_polon:utworz-import-absencji",
        ImportPlikuAbsencji,
        id="import_polon_absencje",
    ),
    pytest.param(
        "raport_slotow:lista-raport-slotow-uczelnia",
        "raport_slotow:utworz-raport-slotow-uczelnia",
        RaportSlotowUczelnia,
        id="raport_slotow_uczelnia",
    ),
]


@pytest.mark.django_db
@pytest.mark.parametrize(("lista", "nowy", "model"), LISTY)
def test_pusta_lista_przekierowuje_na_formularz(
    admin_client, uczelnia, lista, nowy, model
):
    odpowiedz = admin_client.get(reverse(lista))

    assert odpowiedz.status_code == 302
    assert odpowiedz.url == reverse(nowy)


@pytest.mark.django_db
@pytest.mark.parametrize(("lista", "nowy", "model"), LISTY)
def test_niepusta_lista_bez_przekierowania_i_skryptu(
    admin_client, admin_user, uczelnia, lista, nowy, model
):
    pola = {"owner": admin_user}
    if any(pole.name == "uczelnia" for pole in model._meta.get_fields()):
        pola["uczelnia"] = uczelnia
    baker.make(model, **pola)

    odpowiedz = admin_client.get(reverse(lista))

    assert odpowiedz.status_code == 200
    assert "location.href" not in odpowiedz.content.decode()
