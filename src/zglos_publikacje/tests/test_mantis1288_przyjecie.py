"""Mantis 1288: mail do zgłaszającego po dodaniu publikacji do bazy BPP.

* redaktor dodaje rekord ze zgłoszenia (``?numer_zgloszenia=``) — zgłoszenie
  dostaje status ZAAKCEPTOWANY, wskazuje na rekord, idzie mail z linkiem,
* importer prac oznacza zgłoszenie jako ZAIMPORTOWANE — też idzie mail.
"""

import pytest
from django.core import mail
from model_bakery import baker

from bpp.admin.zglos_publikacje_helpers import (
    UzupelniajWstepneDanePoNumerzeZgloszeniaMixin,
)
from bpp.models import Wydawnictwo_Ciagle
from zglos_publikacje.models import Zgloszenie_Publikacji
from zglos_publikacje.powiadomienia import oznacz_jako_przyjete

S = Zgloszenie_Publikacji.Statusy
EMAIL = "zglaszajacy@example.com"


def _zgl(status=S.NOWY):
    return baker.make(
        Zgloszenie_Publikacji,
        email=EMAIL,
        tytul_oryginalny="Praca zgłoszona do przyjęcia",
        status=status,
        rok=2024,
        rodzaj_zglaszanej_publikacji=1,
    )


@pytest.mark.django_db
def test_oznacz_jako_przyjete_ustawia_status_rekord_i_wysyla_mail(
    django_capture_on_commit_callbacks,
):
    zgl = _zgl()
    rekord = baker.make(Wydawnictwo_Ciagle, rok=2024)

    with django_capture_on_commit_callbacks(execute=True):
        assert oznacz_jako_przyjete(zgl.pk, rekord, "bpp.example.com") is True

    zgl.refresh_from_db()
    assert zgl.status == S.ZAAKCEPTOWANY
    assert zgl.odpowiednik_w_bpp == rekord
    assert zgl.kod_do_edycji is None

    assert len(mail.outbox) == 1
    m = mail.outbox[0]
    assert m.to == [EMAIL]
    assert "dodana do bazy BPP" in m.subject
    assert f"https://bpp.example.com{rekord.get_absolute_url()}" in m.body


@pytest.mark.django_db
@pytest.mark.parametrize(
    "status", [S.ZAAKCEPTOWANY, S.ZAIMPORTOWANY, S.ODRZUCONO, S.SPAM]
)
def test_oznacz_jako_przyjete_pomija_statusy_koncowe(
    status, django_capture_on_commit_callbacks
):
    zgl = _zgl(status=status)
    rekord = baker.make(Wydawnictwo_Ciagle, rok=2024)

    with django_capture_on_commit_callbacks(execute=True):
        assert oznacz_jako_przyjete(zgl.pk, rekord, "bpp.example.com") is False

    zgl.refresh_from_db()
    assert zgl.status == status
    assert mail.outbox == []


class _Baza:
    def response_add(self, request, obj, post_url_continue=None):
        return "odpowiedz"


class _Admin(UzupelniajWstepneDanePoNumerzeZgloszeniaMixin, _Baza):
    pass


@pytest.mark.django_db
def test_response_add_z_numerem_zgloszenia_oznacza_przyjete(
    rf, admin_user, django_capture_on_commit_callbacks
):
    zgl = _zgl()
    rekord = baker.make(Wydawnictwo_Ciagle, rok=2024)
    request = rf.post(f"/admin/bpp/wydawnictwo_ciagle/add/?numer_zgloszenia={zgl.pk}")
    request.user = admin_user

    with django_capture_on_commit_callbacks(execute=True):
        assert _Admin().response_add(request, rekord) == "odpowiedz"

    zgl.refresh_from_db()
    assert zgl.status == S.ZAAKCEPTOWANY
    assert [m.to for m in mail.outbox] == [[EMAIL]]


@pytest.mark.django_db
def test_response_add_bez_numeru_zgloszenia_nic_nie_robi(
    rf, admin_user, django_capture_on_commit_callbacks
):
    zgl = _zgl()
    request = rf.post("/admin/bpp/wydawnictwo_ciagle/add/")
    request.user = admin_user

    with django_capture_on_commit_callbacks(execute=True):
        _Admin().response_add(request, baker.make(Wydawnictwo_Ciagle, rok=2024))

    zgl.refresh_from_db()
    assert zgl.status == S.NOWY
    assert mail.outbox == []
