"""Testy autoryzatora subskrypcji kanałów WWW (channels_broadcast).

``channels_broadcast`` od wersji z modelem bezpieczeństwa NIE pozwala
przeglądarce zasubskrybować kanału z ``?extraChannels=`` bez zgody
konfigurowanego autoryzatora (domyślny ``_deny_all`` odrzuca wszystko).
Widoki ``long_running`` subskrybują kanał operacji przez
``extraChannels=[operation.pk]`` (patrz
``LongRunningSingleObjectChannelSubscriberMixin``), więc bez autoryzatora
pasek postępu nigdy nie dostaje danych — użytkownik musi ręcznie odświeżać.

``authorize_operation_channel`` przywraca dostawę: pozwala zasubskrybować
kanał-stronę operacji wyłącznie jej WŁAŚCICIELOWI.
"""

import uuid

import pytest
from channels_broadcast.core import convert_obj_to_channel_name
from channels_broadcast.security import authorize_extra_channel
from django.contrib.auth.models import AnonymousUser, Group
from model_bakery import baker

from bpp.const import GR_WPROWADZANIE_DANYCH
from import_dyscyplin.models import Import_Dyscyplin
from long_running.authorizers import authorize_operation_channel


@pytest.mark.django_db
def test_owner_moze_subskrybowac_swoja_operacje(operation):
    """Właściciel operacji może zasubskrybować jej kanał (str(pk))."""
    assert authorize_operation_channel(operation.owner, str(operation.pk)) is True


@pytest.mark.django_db
def test_obcy_user_nie_moze_subskrybowac_cudzej_operacji(operation, django_user_model):
    """Inny zalogowany użytkownik NIE może podglądać cudzej operacji."""
    obcy = django_user_model.objects.create_user(username="obcy", password="x")
    assert authorize_operation_channel(obcy, str(operation.pk)) is False


@pytest.mark.django_db
def test_anonim_nie_moze_subskrybowac(operation):
    """Anonim nie ma właściciela — brak dostępu."""
    assert authorize_operation_channel(AnonymousUser(), str(operation.pk)) is False


@pytest.mark.django_db
def test_nieistniejaca_operacja_odrzucona(admin_user):
    """Poprawny UUID, ale żadna operacja o tym pk nie istnieje → odmowa."""
    assert authorize_operation_channel(admin_user, str(uuid.uuid4())) is False


@pytest.mark.django_db
def test_smiec_zamiast_uuid_odrzucony(admin_user):
    """Nazwa kanału niebędąca UUID-em (audience/inny kanał) → odmowa,
    bez wyjątku."""
    assert authorize_operation_channel(admin_user, "channels_broadcast.all") is False
    assert authorize_operation_channel(admin_user, "") is False


@pytest.mark.django_db
def test_wiring_settings_resolwuje_autoryzator(operation):
    """CHANNELS_BROADCAST_SUBSCRIPTION_AUTHORIZER w settings faktycznie wpina
    nasz autoryzator: wejście przez publiczne API channels_broadcast
    (``authorize_extra_channel``) przepuszcza właściciela i odrzuca obcego.

    To broni całości poprawki: gdyby ktoś usunął setting, subskrypcja znów
    wpadłaby w domyślny _deny_all i pasek postępu przestałby działać."""
    assert authorize_extra_channel(operation.owner, str(operation.pk)) is True


# Import dyscyplin: kanał ``import_dyscyplin.import_dyscyplin-<pk>``, wejście
# przez publiczne API (jak consumer), żeby pilnować też ustawienia w settings.


@pytest.fixture
def redaktor(django_user_model):
    user = baker.make(django_user_model)
    user.groups.add(Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)[0])
    return user


@pytest.mark.django_db
def test_import_dyscyplin_wlasciciel_dostaje_kanal(redaktor):
    imp = baker.make(Import_Dyscyplin, owner=redaktor)
    assert authorize_extra_channel(redaktor, convert_obj_to_channel_name(imp))


@pytest.mark.django_db
def test_import_dyscyplin_superuzytkownik_tylko_swoj(admin_user, redaktor):
    """Jak na stronie: superużytkownik nie potrzebuje grupy, ale cudzego
    importu nie zobaczy."""
    swoj = baker.make(Import_Dyscyplin, owner=admin_user)
    cudzy = baker.make(Import_Dyscyplin, owner=redaktor)
    assert authorize_extra_channel(admin_user, convert_obj_to_channel_name(swoj))
    assert not authorize_extra_channel(admin_user, convert_obj_to_channel_name(cudzy))


@pytest.mark.django_db
def test_import_dyscyplin_bez_prawa_do_strony_odmowa(redaktor, django_user_model):
    imp = baker.make(Import_Dyscyplin, owner=redaktor)
    kanal = convert_obj_to_channel_name(imp)

    inny = baker.make(django_user_model)
    inny.groups.set(redaktor.groups.all())
    assert not authorize_extra_channel(inny, kanal)
    assert not authorize_extra_channel(AnonymousUser(), kanal)
    assert not authorize_extra_channel(None, kanal)

    redaktor.groups.clear()  # właściciel, któremu odebrano uprawnienia
    assert not authorize_extra_channel(redaktor, kanal)


@pytest.mark.django_db
def test_import_dyscyplin_inne_modele_i_smieci_odmowa(redaktor):
    imp = baker.make(Import_Dyscyplin, owner=redaktor)
    for kanal in (
        convert_obj_to_channel_name(redaktor),
        f"import_dyscyplin.kolumna-{imp.pk}",
        f"import_dyscyplin.import_dyscyplin-{imp.pk + 1}",
        f"import_dyscyplin.import_dyscyplin-0{imp.pk}",
        f"import_dyscyplin.import_dyscyplin-{imp.pk}\n",
        f"x.import_dyscyplin.import_dyscyplin-{imp.pk}",
        "import_dyscyplin.import_dyscyplin-",
        "import_dyscyplin.import_dyscyplin--1",
        "import_dyscyplin.import_dyscyplin-abc",
        "import_dyscyplin.import_dyscyplin-" + "9" * 5000,
        "import_dyscyplin.import_dyscyplin-" + "9" * 18,
        "nie.ma-1",
        "-",
        "{}",
    ):
        assert not authorize_extra_channel(redaktor, kanal), kanal
