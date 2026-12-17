"""Kolejka eksportu PBN w instalacji z kilkoma uczelniami.

Praca współautorska kilku uczelni idzie do PBN osobno z każdej uczelni, na jej
profil instytucji — więc aktywny wpis kolejki jest jeden na rekord I uczelnię,
a nie jeden na rekord.
"""

from unittest.mock import patch

import pytest
from django.db import IntegrityError, transaction
from django.urls import reverse
from model_bakery import baker

from bpp.models import Uczelnia, Wydawnictwo_Ciagle
from pbn_api.exceptions import AlreadyEnqueuedError
from pbn_export_queue.models import PBN_Export_Queue


@pytest.fixture(autouse=True)
def _typ_autor(typ_odpowiedzialnosci_autor):
    """``dodaj_autora`` potrzebuje typu „aut.”. Słowniki z seedu bywają na CI
    zmiecione przez wcześniejszy test transakcyjny (TRUNCATE), więc nie
    zakładamy, że są w bazie."""


@pytest.fixture
def druga_uczelnia(uczelnia):
    return baker.make(Uczelnia, skrot="U2", nazwa="Druga uczelnia")


@pytest.fixture
def praca(db):
    return baker.make(Wydawnictwo_Ciagle, tytul_oryginalny="Praca wspólna")


def _wpis(praca, user, uczelnia):
    return PBN_Export_Queue.objects.sprobuj_utowrzyc_wpis(
        user, praca, uczelnia=uczelnia
    )


@pytest.mark.django_db
def test_ta_sama_praca_w_kolejce_dla_dwoch_uczelni(
    praca, admin_user, uczelnia, druga_uczelnia
):
    a = _wpis(praca, admin_user, uczelnia)
    b = _wpis(praca, admin_user, druga_uczelnia)

    assert {a.uczelnia, b.uczelnia} == {uczelnia, druga_uczelnia}
    with pytest.raises(AlreadyEnqueuedError):
        _wpis(praca, admin_user, uczelnia)


@pytest.mark.django_db
def test_jedna_uczelnia_jeden_wpis_na_prace(praca, admin_user, uczelnia):
    """Przy jednej uczelni wpis bez uczelni (legacy) i wpis tej uczelni to ta
    sama sprawa — drugi się nie dokłada."""
    _wpis(praca, admin_user, None)
    with pytest.raises(AlreadyEnqueuedError):
        _wpis(praca, admin_user, uczelnia)


@pytest.mark.django_db
def test_unikat_w_bazie_laczy_wpisy_bez_uczelni(praca, admin_user, druga_uczelnia):
    PBN_Export_Queue.objects.create(rekord_do_wysylki=praca, zamowil=admin_user)
    with pytest.raises(IntegrityError), transaction.atomic():
        PBN_Export_Queue.objects.create(rekord_do_wysylki=praca, zamowil=admin_user)


@pytest.mark.django_db
def test_unikat_w_bazie_per_uczelnia(praca, admin_user, uczelnia, druga_uczelnia):
    PBN_Export_Queue.objects.create(
        rekord_do_wysylki=praca, zamowil=admin_user, uczelnia=uczelnia
    )
    PBN_Export_Queue.objects.create(
        rekord_do_wysylki=praca, zamowil=admin_user, uczelnia=druga_uczelnia
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        PBN_Export_Queue.objects.create(
            rekord_do_wysylki=praca, zamowil=admin_user, uczelnia=uczelnia
        )


@pytest.mark.django_db
def test_kolizja_unikatu_to_already_enqueued(
    praca, admin_user, uczelnia, druga_uczelnia
):
    """Wyścig: szybkie sprawdzenie nie zobaczyło wpisu, unikat w bazie
    zamienia kolizję na domenowe „już w kolejce”."""
    PBN_Export_Queue.objects.create(
        rekord_do_wysylki=praca, zamowil=admin_user, uczelnia=uczelnia
    )
    with (
        patch.object(
            PBN_Export_Queue.objects,
            "filter_rekord_do_wysylki",
            return_value=PBN_Export_Queue.objects.none(),
        ),
        pytest.raises(AlreadyEnqueuedError),
    ):
        _wpis(praca, admin_user, uczelnia)


@pytest.mark.django_db
def test_ponowna_wysylka_nie_blokowana_wpisem_innej_uczelni(
    praca, admin_user, uczelnia, druga_uczelnia
):
    zakonczony = _wpis(praca, admin_user, uczelnia)
    zakonczony.wysylke_zakonczono = zakonczony.zamowiono
    zakonczony.zakonczono_pomyslnie = False
    zakonczony.save()
    _wpis(praca, admin_user, druga_uczelnia)

    zakonczony.prepare_for_resend(user=admin_user)

    zakonczony.refresh_from_db()
    assert zakonczony.wysylke_zakonczono is None


@pytest.mark.django_db
def test_ponowna_wysylka_blokowana_wpisem_tej_samej_uczelni(
    praca, admin_user, uczelnia, druga_uczelnia
):
    zakonczony = _wpis(praca, admin_user, uczelnia)
    zakonczony.wysylke_zakonczono = zakonczony.zamowiono
    zakonczony.save()
    _wpis(praca, admin_user, uczelnia)

    with pytest.raises(AlreadyEnqueuedError):
        zakonczony.prepare_for_resend(user=admin_user)


@pytest.mark.django_db
def test_kosz_blokowany_wpisem_dowolnej_uczelni(
    praca, admin_user, uczelnia, druga_uczelnia
):
    from pbn_export_queue.operacje import aktywny_wpis

    wpis = _wpis(praca, admin_user, druga_uczelnia)
    assert aktywny_wpis(praca) == wpis


# --- widoczność uczelni wpisu ------------------------------------------------


@pytest.mark.django_db
def test_admin_kolejki_pokazuje_uczelnie_przy_kilku(
    praca, admin_client, admin_user, uczelnia, druga_uczelnia
):
    _wpis(praca, admin_user, druga_uczelnia)

    res = admin_client.get(
        reverse("admin:pbn_export_queue_pbn_export_queue_changelist")
    )

    assert res.status_code == 200
    assert "uczelnia" in res.context["cl"].list_display
    assert "Druga uczelnia" in res.content.decode()


@pytest.mark.django_db
def test_admin_kolejki_bez_kolumny_uczelni_przy_jednej(
    praca, admin_client, admin_user, uczelnia
):
    _wpis(praca, admin_user, uczelnia)
    res = admin_client.get(
        reverse("admin:pbn_export_queue_pbn_export_queue_changelist")
    )
    assert "uczelnia" not in res.context["cl"].list_display


@pytest.mark.django_db
def test_admin_nie_pozwala_zmienic_uczelni_wpisu(
    praca, admin_client, admin_user, uczelnia, druga_uczelnia
):
    wpis = _wpis(praca, admin_user, uczelnia)
    res = admin_client.get(
        reverse("admin:pbn_export_queue_pbn_export_queue_change", args=[wpis.pk])
    )
    assert "uczelnia" not in res.context["adminform"].form.fields


# --- wysyłka partii ---------------------------------------------------------


@pytest.mark.django_db
def test_partia_kolejkuje_wpis_swojej_uczelni_obok_cudzego(
    praca, admin_user, uczelnia, druga_uczelnia
):
    from pbn_export_queue.tasks import queue_pbn_export_batch

    cudzy = _wpis(praca, admin_user, druga_uczelnia)
    with patch("pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn.delay") as delay:
        queue_pbn_export_batch(
            "bpp", "wydawnictwo_ciagle", [praca.pk], admin_user.pk, uczelnia.pk
        )

    nowy = PBN_Export_Queue.objects.get(uczelnia=uczelnia)
    delay.assert_called_once_with(nowy.pk)
    assert nowy.pk != cudzy.pk


@pytest.mark.django_db
def test_partia_uczelni_ktorej_juz_nie_ma_nic_nie_kolejkuje(
    praca, admin_user, uczelnia
):
    from pbn_export_queue.tasks import queue_pbn_export_batch

    with patch("pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn.delay") as delay:
        queue_pbn_export_batch(
            "bpp", "wydawnictwo_ciagle", [praca.pk], admin_user.pk, 999_999
        )

    assert not PBN_Export_Queue.objects.exists()
    delay.assert_not_called()


@pytest.mark.django_db
def test_partia_bez_uczelni_przy_kilku_uczelniach_nic_nie_kolejkuje(
    praca, admin_user, uczelnia, druga_uczelnia
):
    from pbn_export_queue.tasks import queue_pbn_export_batch

    with patch("pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn.delay"):
        queue_pbn_export_batch("bpp", "wydawnictwo_ciagle", [praca.pk], admin_user.pk)

    assert not PBN_Export_Queue.objects.exists()


@pytest.mark.django_db
def test_ponowna_wysylka_wpisu_bez_uczelni_blokowana_wpisem_dowolnej(
    praca, admin_user, uczelnia, druga_uczelnia
):
    legacy = PBN_Export_Queue.objects.create(
        rekord_do_wysylki=praca, zamowil=admin_user
    )
    legacy.wysylke_zakonczono = legacy.zamowiono
    legacy.save()
    _wpis(praca, admin_user, uczelnia)

    with pytest.raises(AlreadyEnqueuedError):
        legacy.prepare_for_resend(user=admin_user)


# --- jedno zlecenie → wpis dla każdej uczelni współautorów ------------------


def _wlacz_wysylke(*uczelnie):
    for u in uczelnie:
        u.pbn_integracja = True
        u.pbn_aktualizuj_na_biezaco = True
        u.save()


def _praca_wspolna(*uczelnie):
    from bpp.models import Autor, Jednostka

    praca = baker.make(Wydawnictwo_Ciagle, tytul_oryginalny="Praca wspólna")
    for u in uczelnie:
        praca.dodaj_autora(
            baker.make(Autor, imiona="Jan", nazwisko="Kowalski"),
            baker.make(Jednostka, uczelnia=u, skupia_pracownikow=True),
        )
    return praca


@pytest.mark.django_db
def test_zlecenie_rozsyla_do_uczelni_wspolautorow(admin_user, uczelnia, druga_uczelnia):
    _wlacz_wysylke(uczelnia, druga_uczelnia)
    praca = _praca_wspolna(uczelnia, druga_uczelnia)

    wpisy = PBN_Export_Queue.objects.sprobuj_utworzyc_wpisy(
        admin_user, praca, uczelnia=druga_uczelnia
    )

    # Pierwszy — uczelni zlecającej.
    assert [w.uczelnia for w in wpisy] == [druga_uczelnia, uczelnia]


@pytest.mark.django_db
def test_rozsylanie_pomija_uczelnie_bez_wysylki_do_pbn(
    admin_user, uczelnia, druga_uczelnia
):
    _wlacz_wysylke(uczelnia)
    praca = _praca_wspolna(uczelnia, druga_uczelnia)

    wpisy = PBN_Export_Queue.objects.sprobuj_utworzyc_wpisy(
        admin_user, praca, uczelnia=uczelnia
    )

    assert [w.uczelnia for w in wpisy] == [uczelnia]


@pytest.mark.django_db
def test_rozsylanie_przy_jednej_uczelni_jeden_wpis(admin_user, uczelnia):
    _wlacz_wysylke(uczelnia)
    praca = _praca_wspolna(uczelnia)
    wpisy = PBN_Export_Queue.objects.sprobuj_utworzyc_wpisy(
        admin_user, praca, uczelnia=uczelnia
    )
    assert len(wpisy) == 1


@pytest.mark.django_db
def test_rozsylanie_doklada_brakujace_i_rzuca_gdy_wszystkie_sa(
    admin_user, uczelnia, druga_uczelnia
):
    _wlacz_wysylke(uczelnia, druga_uczelnia)
    praca = _praca_wspolna(uczelnia, druga_uczelnia)
    _wpis(praca, admin_user, uczelnia)

    (nowy,) = PBN_Export_Queue.objects.sprobuj_utworzyc_wpisy(
        admin_user, praca, uczelnia=uczelnia
    )
    assert nowy.uczelnia == druga_uczelnia

    with pytest.raises(AlreadyEnqueuedError):
        PBN_Export_Queue.objects.sprobuj_utworzyc_wpisy(
            admin_user, praca, uczelnia=uczelnia
        )


@pytest.mark.django_db
def test_wyslij_z_formularza_tworzy_wpis_dla_kazdej_uczelni(
    rf, admin_user, uczelnia, druga_uczelnia
):
    from django.contrib.messages.storage.fallback import FallbackStorage

    from bpp.admin.helpers.pbn_api.gui import (
        sprobuj_utworzyc_zlecenie_eksportu_do_PBN_gui,
    )

    _wlacz_wysylke(uczelnia, druga_uczelnia)
    praca = _praca_wspolna(uczelnia, druga_uczelnia)
    request = rf.post("/")
    request.user = admin_user
    request._uczelnia = uczelnia
    request.session = {}
    request._messages = FallbackStorage(request)

    with (
        patch(
            "bpp.admin.helpers.pbn_api.gui."
            "sprawdz_czy_ustawiono_wysylke_tego_charakteru_formalnego_gui",
            return_value=True,
        ),
        patch(
            "bpp.admin.helpers.pbn_api.gui."
            "sprawdz_wysylke_do_pbn_w_parametrach_uczelni_gui",
            return_value=True,
        ),
        patch("bpp.admin.helpers.pbn_api.gui.task_sprobuj_wyslac_do_pbn") as task,
    ):
        sprobuj_utworzyc_zlecenie_eksportu_do_PBN_gui(request, praca)

    assert {w.uczelnia for w in PBN_Export_Queue.objects.all()} == {
        uczelnia,
        druga_uczelnia,
    }
    assert task.delay_on_commit.call_count == 2
    komunikaty = [str(m) for m in request._messages]
    assert any("Druga uczelnia" in k for k in komunikaty)


# --- czeka, aż ktoś się zaloguje na stronie uczelni --------------------------


@pytest.mark.django_db
def test_logowanie_innego_uzytkownika_przejmuje_czekajacy_wpis(
    admin_user, uczelnia, druga_uczelnia, django_capture_on_commit_callbacks
):
    from bpp.models import BppUser
    from pbn_export_queue.tasks import kolejka_ponow_wysylke_prac_po_zalogowaniu

    praca = baker.make(Wydawnictwo_Ciagle)
    czekajacy = _wpis(praca, admin_user, druga_uczelnia)
    czekajacy.retry_after_user_authorised = True
    czekajacy.save()
    redaktor_b = baker.make(BppUser, username="redaktor_b")
    redaktor_b.zapisz_pbn_token(druga_uczelnia, "token-" + "b")

    with (
        patch("pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn.delay") as delay,
        django_capture_on_commit_callbacks(execute=True),
    ):
        kolejka_ponow_wysylke_prac_po_zalogowaniu(redaktor_b.pk, druga_uczelnia.pk)

    czekajacy.refresh_from_db()
    assert czekajacy.zamowil == redaktor_b
    assert "Przejęte do wysyłki" in czekajacy.komunikat
    delay.assert_called_once_with(czekajacy.pk)


@pytest.mark.django_db
def test_logowanie_nie_przejmuje_wpisu_zlecajacego_z_tokenem(
    admin_user, uczelnia, druga_uczelnia
):
    from bpp.models import BppUser
    from pbn_export_queue.tasks import kolejka_ponow_wysylke_prac_po_zalogowaniu

    admin_user.zapisz_pbn_token(druga_uczelnia, "token-" + "a")
    praca = baker.make(Wydawnictwo_Ciagle)
    czekajacy = _wpis(praca, admin_user, druga_uczelnia)
    czekajacy.retry_after_user_authorised = True
    czekajacy.save()
    redaktor_b = baker.make(BppUser, username="redaktor_b")

    with patch("pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn.delay") as delay:
        kolejka_ponow_wysylke_prac_po_zalogowaniu(redaktor_b.pk, druga_uczelnia.pk)

    czekajacy.refresh_from_db()
    assert czekajacy.zamowil == admin_user
    delay.assert_not_called()


@pytest.mark.django_db
def test_logowanie_nie_przejmuje_wpisow_innej_uczelni(
    admin_user, uczelnia, druga_uczelnia
):
    from bpp.models import BppUser
    from pbn_export_queue.tasks import kolejka_ponow_wysylke_prac_po_zalogowaniu

    praca = baker.make(Wydawnictwo_Ciagle)
    czekajacy = _wpis(praca, admin_user, uczelnia)
    czekajacy.retry_after_user_authorised = True
    czekajacy.save()
    redaktor_b = baker.make(BppUser, username="redaktor_b")

    with patch("pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn.delay"):
        kolejka_ponow_wysylke_prac_po_zalogowaniu(redaktor_b.pk, druga_uczelnia.pk)

    czekajacy.refresh_from_db()
    assert czekajacy.zamowil == admin_user


def _czekajacy(praca, user, uczelnia, **kw):
    wpis = PBN_Export_Queue.objects.sprobuj_utowrzyc_wpis(
        user, praca, uczelnia=uczelnia, **kw
    )
    wpis.retry_after_user_authorised = True
    wpis.save()
    return wpis


@pytest.mark.django_db
def test_logowanie_przejmuje_tez_wycofanie(
    admin_user, uczelnia, druga_uczelnia, django_capture_on_commit_callbacks
):
    from bpp.models import BppUser
    from pbn_export_queue.tasks import kolejka_ponow_wysylke_prac_po_zalogowaniu

    wycofanie = _czekajacy(
        baker.make(Wydawnictwo_Ciagle),
        admin_user,
        druga_uczelnia,
        operacja=PBN_Export_Queue.Operacja.WYCOFANIE,
    )
    redaktor_b = baker.make(BppUser, username="redaktor_b")
    redaktor_b.zapisz_pbn_token(druga_uczelnia, "token-" + "b")

    with (
        patch("pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn.delay") as delay,
        django_capture_on_commit_callbacks(execute=True),
    ):
        kolejka_ponow_wysylke_prac_po_zalogowaniu(redaktor_b.pk, druga_uczelnia.pk)

    wycofanie.refresh_from_db()
    assert wycofanie.zamowil == redaktor_b
    assert "Przejęte do wycofania z PBN" in wycofanie.komunikat
    delay.assert_called_once_with(wycofanie.pk)


@pytest.mark.django_db
def test_logowanie_konta_wysylajacego_jako_inne_bez_tokenu_nie_przejmuje(
    admin_user, uczelnia, druga_uczelnia, django_capture_on_commit_callbacks
):
    from bpp.models import BppUser
    from pbn_export_queue.tasks import kolejka_ponow_wysylke_prac_po_zalogowaniu

    czekajacy = _czekajacy(baker.make(Wydawnictwo_Ciagle), admin_user, druga_uczelnia)
    konto_c = baker.make(BppUser, username="konto_c")
    redaktor_b = baker.make(
        BppUser, username="redaktor_b", przedstawiaj_w_pbn_jako=konto_c
    )
    redaktor_b.zapisz_pbn_token(druga_uczelnia, "token-" + "b")

    with (
        patch("pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn.delay") as delay,
        django_capture_on_commit_callbacks(execute=True),
    ):
        kolejka_ponow_wysylke_prac_po_zalogowaniu(redaktor_b.pk, druga_uczelnia.pk)

    czekajacy.refresh_from_db()
    assert czekajacy.zamowil == admin_user
    delay.assert_not_called()


@pytest.mark.django_db
def test_wyslij_od_razu_kolejkuje_uczelnie_wspolautorow(
    rf, admin_user, uczelnia, druga_uczelnia
):
    from django.contrib.messages.storage.fallback import FallbackStorage

    from bpp.admin.helpers.pbn_api.gui import sprobuj_wyslac_do_pbn_gui

    _wlacz_wysylke(uczelnia, druga_uczelnia)
    praca = _praca_wspolna(uczelnia, druga_uczelnia)
    request = rf.post("/")
    request.user = admin_user
    request.session = {}
    request._messages = FallbackStorage(request)

    with (
        patch(
            "bpp.admin.helpers.pbn_api.gui."
            "sprawdz_czy_ustawiono_wysylke_tego_charakteru_formalnego_gui",
            return_value=True,
        ),
        patch(
            "bpp.admin.helpers.pbn_api.gui."
            "sprawdz_wysylke_do_pbn_w_parametrach_uczelni_gui",
            return_value=uczelnia,
        ),
        patch("bpp.admin.helpers.pbn_api.gui.sprobuj_wyslac_do_pbn") as od_razu,
        patch("bpp.admin.helpers.pbn_api.gui.task_sprobuj_wyslac_do_pbn") as task,
    ):
        sprobuj_wyslac_do_pbn_gui(request, praca, pbn_client=object())

    assert od_razu.call_args.kwargs["uczelnia"] == uczelnia
    assert [w.uczelnia for w in PBN_Export_Queue.objects.all()] == [druga_uczelnia]
    task.delay_on_commit.assert_called_once()
    assert any("Druga uczelnia" in str(m) for m in request._messages)


@pytest.mark.django_db
def test_wyslij_od_razu_przy_jednej_uczelni_bez_kolejki(rf, admin_user, uczelnia):
    from django.contrib.messages.storage.fallback import FallbackStorage

    from bpp.admin.helpers.pbn_api.gui import sprobuj_wyslac_do_pbn_gui

    _wlacz_wysylke(uczelnia)
    praca = _praca_wspolna(uczelnia)
    request = rf.post("/")
    request.user = admin_user
    request.session = {}
    request._messages = FallbackStorage(request)

    with (
        patch(
            "bpp.admin.helpers.pbn_api.gui."
            "sprawdz_czy_ustawiono_wysylke_tego_charakteru_formalnego_gui",
            return_value=True,
        ),
        patch(
            "bpp.admin.helpers.pbn_api.gui."
            "sprawdz_wysylke_do_pbn_w_parametrach_uczelni_gui",
            return_value=uczelnia,
        ),
        patch("bpp.admin.helpers.pbn_api.gui.sprobuj_wyslac_do_pbn"),
    ):
        sprobuj_wyslac_do_pbn_gui(request, praca, pbn_client=object())

    assert not PBN_Export_Queue.objects.exists()


@pytest.mark.django_db
def test_rozsylanie_praca_doktorska_przy_kilku_uczelniach(
    admin_user, uczelnia, druga_uczelnia
):
    """Praca doktorska ma ``autorzy_set`` jako listę — rozsyłanie nie może się
    na niej wywrócić (np. przy scalaniu autorów)."""
    from bpp.models import Jednostka, Praca_Doktorska

    _wlacz_wysylke(uczelnia, druga_uczelnia)
    doktorat = baker.make(
        Praca_Doktorska,
        jednostka=baker.make(Jednostka, uczelnia=druga_uczelnia),
    )

    wpisy = PBN_Export_Queue.objects.sprobuj_utworzyc_wpisy(
        admin_user, doktorat, uczelnia=uczelnia
    )

    assert [w.uczelnia for w in wpisy] == [uczelnia, druga_uczelnia]


# --- ostrzeżenie o uczelni współautorów z wyłączoną wysyłką ------------------


def _request_z_komunikatami(rf, user, uczelnia):
    from django.contrib.messages.storage.fallback import FallbackStorage

    request = rf.post("/")
    request.user = user
    request._uczelnia = uczelnia
    request.session = {}
    request._messages = FallbackStorage(request)
    return request


def _ostrzezenia(request):
    from django.contrib import messages

    return [str(m) for m in request._messages if m.level == messages.WARNING]


@pytest.mark.django_db
def test_uczelnie_pominiete_to_wspolautorzy_z_wylaczona_wysylka(
    uczelnia, druga_uczelnia
):
    _wlacz_wysylke(uczelnia)
    praca = _praca_wspolna(uczelnia, druga_uczelnia)

    assert PBN_Export_Queue.objects.uczelnie_pominiete(praca, uczelnia) == [
        druga_uczelnia
    ]
    _wlacz_wysylke(druga_uczelnia)
    assert PBN_Export_Queue.objects.uczelnie_pominiete(praca, uczelnia) == []


@pytest.mark.django_db
def test_uczelnie_pominiete_przy_jednej_uczelni_puste(uczelnia):
    praca = _praca_wspolna(uczelnia)
    assert PBN_Export_Queue.objects.uczelnie_pominiete(praca, uczelnia) == []


@pytest.mark.django_db
def test_zlecenie_ostrzega_o_uczelni_z_wylaczona_wysylka(
    rf, admin_user, uczelnia, druga_uczelnia
):
    from bpp.admin.helpers.pbn_api.gui import (
        sprobuj_utworzyc_zlecenie_eksportu_do_PBN_gui,
    )

    _wlacz_wysylke(uczelnia)
    praca = _praca_wspolna(uczelnia, druga_uczelnia)
    request = _request_z_komunikatami(rf, admin_user, uczelnia)

    with (
        patch(
            "bpp.admin.helpers.pbn_api.gui."
            "sprawdz_czy_ustawiono_wysylke_tego_charakteru_formalnego_gui",
            return_value=True,
        ),
        patch(
            "bpp.admin.helpers.pbn_api.gui."
            "sprawdz_wysylke_do_pbn_w_parametrach_uczelni_gui",
            return_value=True,
        ),
        patch("bpp.admin.helpers.pbn_api.gui.task_sprobuj_wyslac_do_pbn"),
    ):
        sprobuj_utworzyc_zlecenie_eksportu_do_PBN_gui(request, praca)

    # Wysyłka na własny profil idzie mimo wyłączenia u współautorów.
    assert [w.uczelnia for w in PBN_Export_Queue.objects.all()] == [uczelnia]
    (ostrzezenie,) = _ostrzezenia(request)
    assert "Druga uczelnia" in ostrzezenie
    assert "wyłączoną wysyłkę do PBN" in ostrzezenie


@pytest.mark.django_db
def test_wyslij_od_razu_ostrzega_o_uczelni_z_wylaczona_wysylka(
    rf, admin_user, uczelnia, druga_uczelnia
):
    from bpp.admin.helpers.pbn_api.gui import sprobuj_wyslac_do_pbn_gui

    _wlacz_wysylke(uczelnia)
    praca = _praca_wspolna(uczelnia, druga_uczelnia)
    request = _request_z_komunikatami(rf, admin_user, uczelnia)

    with (
        patch(
            "bpp.admin.helpers.pbn_api.gui."
            "sprawdz_czy_ustawiono_wysylke_tego_charakteru_formalnego_gui",
            return_value=True,
        ),
        patch(
            "bpp.admin.helpers.pbn_api.gui."
            "sprawdz_wysylke_do_pbn_w_parametrach_uczelni_gui",
            return_value=uczelnia,
        ),
        patch("bpp.admin.helpers.pbn_api.gui.sprobuj_wyslac_do_pbn") as od_razu,
        patch("bpp.admin.helpers.pbn_api.gui.task_sprobuj_wyslac_do_pbn"),
    ):
        sprobuj_wyslac_do_pbn_gui(request, praca, pbn_client=object())

    od_razu.assert_called_once()
    assert not PBN_Export_Queue.objects.exists()
    (ostrzezenie,) = _ostrzezenia(request)
    assert "Druga uczelnia" in ostrzezenie


@pytest.mark.django_db
def test_bez_ostrzezenia_gdy_wszystkie_uczelnie_wysylaja(
    rf, admin_user, uczelnia, druga_uczelnia
):
    from bpp.admin.helpers.pbn_api.gui import ostrzez_o_pominietych_uczelniach

    _wlacz_wysylke(uczelnia, druga_uczelnia)
    praca = _praca_wspolna(uczelnia, druga_uczelnia)
    request = _request_z_komunikatami(rf, admin_user, uczelnia)

    ostrzez_o_pominietych_uczelniach(request, praca, uczelnia)

    assert _ostrzezenia(request) == []
