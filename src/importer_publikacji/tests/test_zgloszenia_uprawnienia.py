"""Importer publikacji a uprawnienia do zgłoszeń publikacji.

Te same reguły co w formularzu rekordu z ``?numer_zgloszenia=``: czytanie
zgłoszenia (wiązanie z sesją, kandydaci, dane) wymaga prawa ``view`` albo
``change`` do ``Zgloszenie_Publikacji``, a oznaczenie zgłoszenia jako
przyjętego i skopiowanie jego plików — prawa ``change``. Sam dostęp do
importera (grupa „wprowadzanie danych”) nie wystarcza.
"""

from unittest.mock import patch

import pytest
from django.contrib.auth.models import Permission
from django.urls import reverse

from bpp.models import BppUser
from importer_publikacji.models import ImportSession
from importer_publikacji.tests.test_fd443_regresje import (
    DOI,
    STATUSY,
    _post_fetch,
    _rekord,
    _sesja,
    _uruchom_create_task,
    _zgl,
)
from importer_publikacji.views.publikacja import (
    _dolacz_pliki_pracy,
    _oplaty_ze_zgloszenia,
)
from importer_publikacji.zgloszenia import (
    kandydaci_dla_sesji,
    oznacz_jako_zaimportowane,
    zgloszenie_dozwolone,
    zwiaz_automatycznie,
)


def _nadaj(user, *codenames):
    user.user_permissions.add(
        *Permission.objects.filter(
            content_type__app_label="zglos_publikacje", codename__in=codenames
        )
    )
    # Cache uprawnień ``ModelBackend`` siedzi na instancji.
    for atrybut in ("_perm_cache", "_user_perm_cache"):
        user.__dict__.pop(atrybut, None)
    return user


def _redaktor(username):
    """Osobne konto z dostępem do importera, bez praw do zgłoszeń."""
    from django.contrib.auth.models import Group

    from bpp.const import GR_WPROWADZANIE_DANYCH

    user = BppUser.objects.create_user(username=username)
    user.groups.add(Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)[0])
    return user


@pytest.fixture
def tylko_podglad_user(db):
    return _nadaj(_redaktor("tylko-podglad"), "view_zgloszenie_publikacji")


@pytest.mark.django_db
def test_fetch_jawne_zgloszenie_bez_prawa_do_zgloszen_nie_wiaze(
    client, importer_bez_zgloszen_user
):
    zgl = _zgl(strona_www=f"https://doi.org/{DOI}")
    client.force_login(importer_bez_zgloszen_user)

    response = _post_fetch(client, zgloszenie=zgl.pk)

    assert response.status_code == 302
    assert ImportSession.objects.get().zgloszenie_id is None


@pytest.mark.django_db
def test_zgloszenie_dozwolone_wymaga_prawa_do_czytania(
    importer_bez_zgloszen_user,
):
    zgl = _zgl()

    assert zgloszenie_dozwolone(zgl.pk, None, importer_bez_zgloszen_user) is None
    _nadaj(importer_bez_zgloszen_user, "view_zgloszenie_publikacji")
    assert zgloszenie_dozwolone(zgl.pk, None, importer_bez_zgloszen_user) == zgl


@pytest.mark.django_db
def test_kandydaci_i_auto_wiazanie_bez_prawa_do_zgloszen(
    importer_bez_zgloszen_user,
):
    _zgl(strona_www=f"https://doi.org/{DOI}")
    session = _sesja(importer_bez_zgloszen_user)

    assert not kandydaci_dla_sesji(session).exists()
    assert zwiaz_automatycznie(session) is False
    session.refresh_from_db()
    assert session.zgloszenie_id is None


@pytest.mark.django_db
def test_wybor_kandydata_wymaga_prawa_operatora(client, importer_user):
    """Sesję założył ktoś z prawem do zgłoszeń, wybiera ktoś bez niego."""
    zgl = _zgl(strona_www=f"https://doi.org/{DOI}")
    session = _sesja(importer_user)
    assert kandydaci_dla_sesji(session).filter(pk=zgl.pk).exists()

    client.force_login(_redaktor("inny-redaktor"))

    response = client.post(
        reverse(
            "importer_publikacji:zgloszenie-wybierz",
            kwargs={"session_id": session.pk},
        ),
        {"zgloszenie": zgl.pk},
    )

    assert response.status_code == 400
    session.refresh_from_db()
    assert session.zgloszenie_id is None


@pytest.mark.django_db
def test_oznaczenie_jako_zaimportowane_wymaga_prawa_change(tylko_podglad_user):
    zgl = _zgl()
    session = _sesja(tylko_podglad_user, zgloszenie=zgl)

    assert oznacz_jako_zaimportowane(session, _rekord()) is False
    zgl.refresh_from_db()
    assert zgl.status == STATUSY.NOWY

    _uruchom_create_task(session)
    zgl.refresh_from_db()
    assert zgl.status == STATUSY.NOWY


@pytest.mark.django_db
def test_oznaczenie_sprawdza_osobe_tworzaca_rekord(importer_user, tylko_podglad_user):
    """Rekord tworzy ktoś inny niż twórca sesji — liczy się jego prawo."""
    zgl = _zgl()
    session = _sesja(importer_user, zgloszenie=zgl)

    assert oznacz_jako_zaimportowane(session, _rekord(), tylko_podglad_user) is False
    zgl.refresh_from_db()
    assert zgl.status == STATUSY.NOWY


@pytest.mark.django_db
def test_pliki_zgloszenia_kopiowane_tylko_z_prawem_change(
    importer_user, tylko_podglad_user
):
    zgl = _zgl()
    session = _sesja(tylko_podglad_user, zgloszenie=zgl)

    with patch(
        "bpp.pliki_repozytorium.pliki_zgloszenia", return_value=[]
    ) as mock_pliki:
        _dolacz_pliki_pracy(session, _rekord(), tylko_podglad_user)
        mock_pliki.assert_not_called()

        _dolacz_pliki_pracy(session, _rekord(), importer_user)
        mock_pliki.assert_called_once()


@pytest.mark.django_db
def test_oplaty_ze_zgloszenia_wymagaja_prawa_do_czytania(
    importer_bez_zgloszen_user,
):
    zgl = _zgl()
    session = _sesja(importer_bez_zgloszen_user, zgloszenie=zgl)

    assert _oplaty_ze_zgloszenia(session) == {}
    _nadaj(importer_bez_zgloszen_user, "view_zgloszenie_publikacji")
    assert _oplaty_ze_zgloszenia(session) != {}


@pytest.mark.django_db
def test_prefill_dyscyplin_nie_czyta_zgloszen_bez_prawa(importer_bez_zgloszen_user):
    from importer_publikacji.views.authors import _zgloszenie_dla_prefilla

    zgl = _zgl(doi=DOI)
    zwiazana = _sesja(importer_bez_zgloszen_user, zgloszenie=zgl)
    heurystyka = _sesja(importer_bez_zgloszen_user)

    assert _zgloszenie_dla_prefilla(zwiazana) is None
    assert _zgloszenie_dla_prefilla(heurystyka) is None
