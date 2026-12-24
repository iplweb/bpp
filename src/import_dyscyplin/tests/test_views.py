from importlib import import_module

import pytest
from channels_broadcast.core import convert_obj_to_channel_name
from channels_broadcast.models import Notification
from django.apps import apps
from django.db import transaction
from django.urls import reverse
from django.views.generic import DetailView
from model_bakery import baker

from import_dyscyplin.models import Import_Dyscyplin, Import_Dyscyplin_Row


def wyslij(wd_app, plik):
    assert Import_Dyscyplin.objects.all().count() == 0
    c = wd_app.get(reverse("import_dyscyplin:create")).maybe_follow()
    c.forms["import_dyscyplin_form"]["plik"].value = [
        plik,
    ]
    res = c.forms["import_dyscyplin_form"].submit().maybe_follow()
    assert Import_Dyscyplin.objects.all().count() == 1

    return res


def wyslij_i_przeanalizuj(wd_app, plik):
    wyslij(wd_app, plik)

    i = Import_Dyscyplin.objects.all().first()
    i.stworz_kolumny()

    if not i.stan == Import_Dyscyplin.STAN.BLEDNY:
        i.zatwierdz_kolumny()

        if not i.stan == Import_Dyscyplin.STAN.BLEDNY:
            i.przeanalizuj()

    i.save()
    return i


def test_CreateImport_DyscyplinView_bledny_plik(wd_app, zly_plik, db):
    with transaction.atomic():
        wyslij_i_przeanalizuj(wd_app, zly_plik)

    assert Import_Dyscyplin.objects.all().count() == 1
    i = Import_Dyscyplin.objects.all().first()
    assert i.bledny
    assert i.stan == Import_Dyscyplin.STAN.BLEDNY


def test_CreateImport_DyscyplinView_dobry_plik(wd_app, test1_xlsx, db):
    with transaction.atomic():
        wyslij_i_przeanalizuj(wd_app, test1_xlsx)

    assert Import_Dyscyplin.objects.all().count() == 1
    i = Import_Dyscyplin.objects.all().first()
    assert i.bledny is False
    assert i.stan == Import_Dyscyplin.STAN.PRZEANALIZOWANY


def test_ListImport_Dyscyplin(wd_app, test1_xlsx):
    wyslij_i_przeanalizuj(wd_app, test1_xlsx)
    res = wd_app.get(reverse("import_dyscyplin:index"))
    assert "test1" in res.testbody
    assert ".xlsx" in res.testbody


def test_UruchomPrzetwarzanieImport_Dyscyplin(csrf_exempt_wd_app, test1_xlsx):
    wyslij(csrf_exempt_wd_app, test1_xlsx)

    i = Import_Dyscyplin.objects.all().first()
    i.stworz_kolumny()
    i.zatwierdz_kolumny()
    i.save()

    g = csrf_exempt_wd_app.post(reverse("import_dyscyplin:przetwarzaj", args=(i.pk,)))
    assert g.json["status"] == "ok"


def test_UsunImport_Dyscyplin(csrf_exempt_wd_app, test1_xlsx, db):
    wyslij(csrf_exempt_wd_app, test1_xlsx)
    assert Import_Dyscyplin.objects.all().count() == 1
    i = Import_Dyscyplin.objects.all().first()
    g = csrf_exempt_wd_app.post(
        reverse("import_dyscyplin:usun", args=(i.pk,))
    ).maybe_follow()
    assert "Brak informacji o importowanych" in g.testbody
    assert Import_Dyscyplin.objects.all().count() == 0


def test_API_Do_IntegracjiView(wd_app, test1_xlsx, autor_jan_nowak):
    i = wyslij_i_przeanalizuj(wd_app, test1_xlsx)
    i.integruj_dyscypliny()

    r = Import_Dyscyplin_Row.objects.all().first()
    r.autor = autor_jan_nowak
    r.stan = Import_Dyscyplin_Row.STAN.NOWY
    r.save()

    res = wd_app.get(reverse("import_dyscyplin:api_do_integracji", args=(i.pk,)))
    assert len(res.json["data"]) == 1
    assert res.json["data"][0]["nazwisko"] == "Kowalski"


def test_API_Nie_Do_IntegracjiView(wd_app, test1_xlsx):
    i = wyslij_i_przeanalizuj(wd_app, test1_xlsx)

    res = wd_app.get(reverse("import_dyscyplin:api_nie_do_integracji", args=(i.pk,)))
    assert len(res.json["data"]) == 6


def test_API_Zintegrowane(wd_app, test1_xlsx):
    i = wyslij_i_przeanalizuj(wd_app, test1_xlsx)

    r = Import_Dyscyplin_Row.objects.all().first()
    r.stan = Import_Dyscyplin_Row.STAN.ZINTEGROWANY
    r.save()

    res = wd_app.get(reverse("import_dyscyplin:api_zintegrowane", args=(i.pk,)))
    assert len(res.json["data"]) == 1


def test_UruchomIntegracjeImport_DyscyplinView(
    csrf_exempt_wd_app, wprowadzanie_danych_user, test1_xlsx
):
    i = wyslij_i_przeanalizuj(csrf_exempt_wd_app, test1_xlsx)
    i.integruj_dyscypliny()
    i.owner = wprowadzanie_danych_user
    i.save()

    res = csrf_exempt_wd_app.post(reverse("import_dyscyplin:integruj", args=(i.pk,)))
    assert res.json["status"] == "ok"


def test_szczegoly_przekierowuja_do_okreslania_kolumn(wd_app, test1_xlsx, db):
    """W stanie „określanie opcji importu” szczegóły przekierowuje serwer
    (dawniej skrypt na stronie)."""
    wyslij(wd_app, test1_xlsx)
    i = Import_Dyscyplin.objects.get()
    # Stan zmieniają tylko przejścia FSM — w teście ustawiamy go wprost w bazie.
    Import_Dyscyplin.objects.filter(pk=i.pk).update(
        stan=Import_Dyscyplin.STAN.OKRESLANIE_OPCJI_IMPORTU
    )

    res = wd_app.get(reverse("import_dyscyplin:detail", args=(i.pk,)))
    assert res.status_code == 302
    assert res.location.endswith(
        reverse("import_dyscyplin:okresl_kolumny", args=(i.pk,))
    )


def _import_z_powiadomieniem(owner, stan):
    imp = baker.make(Import_Dyscyplin, owner=owner, stan=stan)
    powiadomienie = Notification.objects.create(
        channel_name=convert_obj_to_channel_name(imp), values={"url": "/"}
    )
    return imp, powiadomienie


@pytest.mark.parametrize(
    "stan, widok",
    [
        (Import_Dyscyplin.STAN.ZINTEGROWANY, "detail"),
        (Import_Dyscyplin.STAN.OKRESLANIE_OPCJI_IMPORTU, "okresl_kolumny"),
    ],
)
def test_wczytanie_strony_uniewaznia_zalegle_przekierowania(
    wd_app, wprowadzanie_danych_user, stan, widok
):
    """Strona pokazuje aktualny stan, więc wcześniejsze przekierowania nie mogą
    jej przeładować po podłączeniu gniazda. Innych importów to nie rusza."""
    imp, swoje = _import_z_powiadomieniem(wprowadzanie_danych_user, stan)
    _, inne = _import_z_powiadomieniem(wprowadzanie_danych_user, stan)

    wd_app.get(reverse(f"import_dyscyplin:{widok}", args=(imp.pk,)), status=200)

    swoje.refresh_from_db()
    inne.refresh_from_db()
    assert swoje.acknowledged
    assert not inne.acknowledged


def test_cudzy_import_nie_uniewaznia_przekierowan(wd_app, admin_user):
    imp, powiadomienie = _import_z_powiadomieniem(
        admin_user, Import_Dyscyplin.STAN.ZINTEGROWANY
    )
    wd_app.get(reverse("import_dyscyplin:detail", args=(imp.pk,)), status=404)
    powiadomienie.refresh_from_db()
    assert not powiadomienie.acknowledged


def test_powiadomienie_po_odczycie_stanu_zostaje(
    wd_app, wprowadzanie_danych_user, mocker
):
    """Zadanie skończone między odczytem importu a podłączeniem gniazda musi
    dojść — tu kończy się tuż po odczycie."""
    imp = baker.make(
        Import_Dyscyplin,
        owner=wprowadzanie_danych_user,
        stan=Import_Dyscyplin.STAN.NOWY,
    )
    powiadomienia = []
    oryginal = DetailView.get_object

    def get_object(self, *args, **kw):
        obj = oryginal(self, *args, **kw)
        powiadomienia.append(
            Notification.objects.create(
                channel_name=convert_obj_to_channel_name(imp), values={"url": "/"}
            )
        )
        return obj

    mocker.patch.object(DetailView, "get_object", get_object)
    wd_app.get(reverse("import_dyscyplin:detail", args=(imp.pk,)))

    powiadomienia[-1].refresh_from_db()
    assert not powiadomienia[-1].acknowledged


@pytest.mark.parametrize(
    "stan",
    [Import_Dyscyplin.STAN.NOWY, Import_Dyscyplin.STAN.OPCJE_IMPORTU_OKRESLONE],
)
def test_powrot_z_nieudanego_zadania_nie_zleca_go_ponownie(
    wd_app, wprowadzanie_danych_user, stan
):
    imp = baker.make(Import_Dyscyplin, owner=wprowadzanie_danych_user, stan=stan)
    url = reverse("import_dyscyplin:detail", args=(imp.pk,))

    assert "data-import-start-url" in wd_app.get(url).text

    res = wd_app.get(url + "?notification=1")
    assert "data-import-start-url" not in res.text
    assert "Nie udało się przetworzyć pliku" in res.text


def test_migracja_potwierdza_tylko_przekierowania_importu_dyscyplin(db):
    migracja = import_module(
        "import_dyscyplin.migrations.0025_potwierdz_zalegle_przekierowania"
    )
    stare = Notification.objects.create(
        channel_name="import_dyscyplin.import_dyscyplin-1", values={"url": "/"}
    )
    inne = Notification.objects.create(channel_name="cos-innego", values={"url": "/"})

    migracja.potwierdz(apps, None)

    stare.refresh_from_db()
    inne.refresh_from_db()
    assert stare.acknowledged
    assert not inne.acknowledged
