"""Formularz rekordu z ``?numer_zgloszenia=`` wymaga prawa do zgłoszeń.

Bez prawa podglądu zgłoszeń (grupa „zgłoszenia publikacji” albo uprawnienie
``view``/``change`` do ``Zgloszenie_Publikacji``) numer zgłoszenia jest
pomijany: formularz nie dostaje danych zgłoszenia, rekord — jego plików,
a samo zgłoszenie nie zmienia stanu.
"""

import pytest
from django.contrib.auth.models import Group, Permission
from django.contrib.messages.storage.fallback import FallbackStorage
from django.core import mail
from django.urls import reverse
from model_bakery import baker

from bpp import const
from bpp.admin.zglos_publikacje_helpers import (
    KorzystaZNumeruZgloszeniaMixin,
    UzupelniajWstepneDanePoNumerzeZgloszeniaMixin,
)
from bpp.const import NUMER_ZGLOSZENIA_PARAM
from bpp.models import Wydawnictwo_Ciagle
from zglos_publikacje.models import Zgloszenie_Publikacji

S = Zgloszenie_Publikacji.Statusy


@pytest.fixture
def redaktor_app(webtest_app, wprowadzanie_danych_user):
    """Redaktor z grupy „wprowadzanie danych” — bez prawa do zgłoszeń."""
    wprowadzanie_danych_user.is_staff = True
    wprowadzanie_danych_user.save()
    webtest_app.set_user(wprowadzanie_danych_user)
    return webtest_app


def _url_dodawania(zgloszenie):
    return (
        reverse("admin:bpp_wydawnictwo_ciagle_add")
        + f"?{NUMER_ZGLOSZENIA_PARAM}={zgloszenie.pk}"
    )


def test_formularz_bez_prawa_do_zgloszen_nie_pokazuje_zgloszenia(
    redaktor_app, zgloszenie_publikacji
):
    page = redaktor_app.get(_url_dodawania(zgloszenie_publikacji))

    form = page.forms["wydawnictwo_ciagle_form"]
    assert form["tytul_oryginalny"].value != "test"
    assert not form.fields.get("autorzy_set-0-autor", [None])[0] or (
        form["autorzy_set-0-autor"].value in ("", None)
    )
    assert "foo@bar.pl" not in page.text
    assert "Nie masz uprawnień do zgłoszeń publikacji" in page.text


def test_formularz_z_grupa_zgloszen_pokazuje_zgloszenie(
    redaktor_app, wprowadzanie_danych_user, zgloszenie_publikacji
):
    grupa = Group.objects.get_or_create(name=const.GR_ZGLOSZENIA_PUBLIKACJI)[0]
    wprowadzanie_danych_user.groups.add(grupa)

    page = redaktor_app.get(_url_dodawania(zgloszenie_publikacji))

    form = page.forms["wydawnictwo_ciagle_form"]
    assert form["autorzy_set-0-autor"].value == str(
        zgloszenie_publikacji.zgloszenie_publikacji_autor_set.first().autor.pk
    )


class _Baza:
    def response_add(self, request, obj, post_url_continue=None):
        return "odpowiedz"


class _Admin(UzupelniajWstepneDanePoNumerzeZgloszeniaMixin, _Baza):
    pass


def _post(rf, user, zgloszenie):
    request = rf.post(
        f"/admin/bpp/wydawnictwo_ciagle/add/?numer_zgloszenia={zgloszenie.pk}"
    )
    request.user = user
    request.session = {}
    request._messages = FallbackStorage(request)
    return request


@pytest.mark.django_db
def test_response_add_bez_prawa_nie_zmienia_zgloszenia(
    rf, normal_django_user, django_capture_on_commit_callbacks
):
    zgl = baker.make(
        Zgloszenie_Publikacji,
        email="z@example.com",
        status=S.NOWY,
        rok=2024,
        rodzaj_zglaszanej_publikacji=1,
    )
    rekord = baker.make(Wydawnictwo_Ciagle, rok=2024)
    request = _post(rf, normal_django_user, zgl)

    with django_capture_on_commit_callbacks(execute=True):
        assert _Admin().response_add(request, rekord) == "odpowiedz"

    zgl.refresh_from_db()
    assert zgl.status == S.NOWY
    assert zgl.object_id is None
    assert mail.outbox == []
    assert any(
        "Nie masz uprawnień" in str(m) for m in request._messages._queued_messages
    )


@pytest.mark.django_db
def test_response_add_z_prawem_view_nie_przyjmuje_zgloszenia(
    rf, normal_django_user, django_capture_on_commit_callbacks
):
    """Samo ``view`` pozwala czytać zgłoszenie, ale nie zmienia jego stanu."""
    normal_django_user.user_permissions.add(
        Permission.objects.get(
            codename="view_zgloszenie_publikacji",
            content_type__app_label="zglos_publikacje",
        )
    )
    zgl = baker.make(
        Zgloszenie_Publikacji,
        email="z@example.com",
        status=S.NOWY,
        rok=2024,
        rodzaj_zglaszanej_publikacji=1,
    )
    rekord = baker.make(Wydawnictwo_Ciagle, rok=2024)
    request = _post(rf, normal_django_user, zgl)

    with django_capture_on_commit_callbacks(execute=True):
        _Admin().response_add(request, rekord)

    zgl.refresh_from_db()
    assert zgl.status == S.NOWY
    assert mail.outbox == []


@pytest.mark.django_db
def test_get_zgloszenie_bez_prawa_zwraca_none(
    rf, normal_django_user, admin_user, zgloszenie_publikacji
):
    req = rf.get("/", {NUMER_ZGLOSZENIA_PARAM: zgloszenie_publikacji.pk})
    req.user = normal_django_user
    assert KorzystaZNumeruZgloszeniaMixin().get_zgloszenie_publikacji(req) is None

    req.user = admin_user
    assert (
        KorzystaZNumeruZgloszeniaMixin().get_zgloszenie_publikacji(req)
        == zgloszenie_publikacji
    )
