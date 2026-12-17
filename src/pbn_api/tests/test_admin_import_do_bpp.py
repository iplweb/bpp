"""Import publikacji PBN do BPP z admina: tylko POST i tylko dla osób,
które mogą dodawać publikacje w BPP."""

from unittest import mock

import pytest
from django.contrib.auth.models import Group, Permission
from django.urls import reverse
from model_bakery import baker

from bpp.const import GR_ZGLOSZENIA_PUBLIKACJI
from bpp.models import BppUser
from pbn_api.admin.publication import PublicationAdmin
from pbn_api.models import Publication

IMPORTER = "pbn_integrator.importer.importuj_publikacje_po_pbn_uid_id"

NAZWY_URL = (
    "admin:pbn_api_publication_import_to_bpp",
    "admin:pbn_api_publication_import_to_bpp_force",
)


def _staff(username, *codenames):
    from bpp.models import Uczelnia

    user = baker.make(BppUser, username=username, is_staff=True)
    for uczelnia in Uczelnia.objects.all():
        user.zapisz_pbn_token(uczelnia, "tok" + "en-pbn")
    user.groups.add(Group.objects.get_or_create(name=GR_ZGLOSZENIA_PUBLIKACJI)[0])
    for codename in ("view_publication", *codenames):
        user.user_permissions.add(Permission.objects.get(codename=codename))
    return user


@pytest.fixture
def publikacja(db):
    return baker.make(Publication, status="ACTIVE")


@pytest.fixture
def redaktor(db):
    return _staff("redaktor", "add_wydawnictwo_ciagle", "add_wydawnictwo_zwarte")


@pytest.mark.parametrize("nazwa_url", NAZWY_URL)
@pytest.mark.django_db
def test_import_bez_uprawnien_do_publikacji_odrzucony(client, publikacja, nazwa_url):
    client.force_login(_staff("bez-uprawnien"))

    with mock.patch(IMPORTER) as importer:
        res = client.post(reverse(nazwa_url, args=[publikacja.pk]))

    assert res.status_code == 403
    importer.assert_not_called()


@pytest.mark.parametrize("nazwa_url", NAZWY_URL)
@pytest.mark.django_db
def test_import_przez_get_odrzucony(client, publikacja, redaktor, nazwa_url):
    client.force_login(redaktor)

    with mock.patch(IMPORTER) as importer:
        res = client.get(reverse(nazwa_url, args=[publikacja.pk]))

    assert res.status_code == 405
    importer.assert_not_called()


@pytest.mark.django_db
def test_import_przez_post_dla_redaktora(client, publikacja, redaktor, uczelnia):
    client.force_login(redaktor)

    with (
        mock.patch.object(
            PublicationAdmin,
            "_pobierz_client_i_jednostke",
            return_value=(mock.Mock(), mock.Mock()),
        ),
        mock.patch(IMPORTER, return_value=None) as importer,
    ):
        res = client.post(
            reverse("admin:pbn_api_publication_import_to_bpp", args=[publikacja.pk])
        )

    assert res.status_code == 302
    importer.assert_called_once()


@pytest.mark.django_db
def test_changelist_importuje_przyciskiem_post(admin_client, publikacja):
    res = admin_client.get(reverse("admin:pbn_api_publication_changelist"))

    url = reverse("admin:pbn_api_publication_import_to_bpp", args=[publikacja.pk])
    tresc = res.content.decode()
    przycisk = tresc.index(f'formaction="{url}" formmethod="post"')
    assert f'href="{url}"' not in tresc
    # Przycisk wysyła formularz listy, który niesie token CSRF.
    formularz = tresc.rindex("<form", 0, przycisk)
    assert 'changelist-form"' in tresc[formularz : tresc.index(">", formularz)]
    assert "csrfmiddlewaretoken" in tresc[formularz:przycisk]
    assert "</form>" not in tresc[formularz:przycisk]
