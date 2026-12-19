"""Integration tests dla `manage.py create_demo_data`."""

import pytest
from django.apps import apps
from django.core.management import call_command
from django.db import connection
from model_bakery import baker

from bpp.demo_data.preflight import REQUIRED_DICTIONARIES
from bpp.models import (
    Autor,
    Jednostka,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Zwarte,
)
from bpp.tests.test_demo_data._flagi import BEZ_DODATKOW


@pytest.fixture
def fixtures_loaded(db):
    """Loaduje minimalny zestaw slownikow dla preflight.

    Uzywa get_or_create / exists()-guard, zeby nie kolidowac z baseline
    danymi wgrywanymi przez migracje (np. Charakter_Formalny, Jezyk).
    """
    for label, _ in REQUIRED_DICTIONARIES:
        app_label, model_name = label.split(".")
        model = apps.get_model(app_label, model_name)
        if not model.objects.exists():
            baker.make(model)


@pytest.mark.django_db
def test_command_smoke_minimal(fixtures_loaded, tmp_path):
    """Minimalny end-to-end: 1 wydz / 1 jedn / 3 aut / 3 WC / 3 WZ."""
    manifest = tmp_path / "m.json"
    call_command(
        "create_demo_data",
        *BEZ_DODATKOW,
        "--wydzialow=1",
        "--jednostek-na-wydzial=1",
        "--autorow=3",
        "--ile-ciaglych=3",
        "--ile-zwartych=3",
        "--zrodel=2",
        "--wydawcow=2",
        "--seed=1",
        f"--manifest-out={manifest}",
        "--batch-size=10",
        "--yes-i-am-sure",
        f"--confirm-db={connection.settings_dict['NAME']}",
    )

    assert manifest.exists()
    # Faza C (#438): „wydział" = jednostka top-level; 1 root + 1 dziecko = 2.
    assert Jednostka.objects.count() == 2
    assert Jednostka.objects.filter(parent__isnull=True).count() == 1
    assert Autor.objects.count() == 3
    assert Wydawnictwo_Ciagle.objects.count() == 3
    # WZ tworzy + potencjalne nadrzedne, stad >=
    assert Wydawnictwo_Zwarte.objects.count() >= 3


@pytest.mark.django_db
def test_command_preflight_fails_when_no_dyscyplina():
    """Preflight musi zlapac brak Dyscyplin_Naukowych ZANIM cokolwiek
    stworzy."""
    # Tworzymy slowniki BEZ dyscyplin
    for label, _ in REQUIRED_DICTIONARIES:
        if label == "bpp.Dyscyplina_Naukowa":
            continue
        app_label, model_name = label.split(".")
        model = apps.get_model(app_label, model_name)
        if not model.objects.exists():
            baker.make(model)

    with pytest.raises(SystemExit):
        call_command(
            "create_demo_data",
            *BEZ_DODATKOW,
            "--wydzialow=1",
            "--jednostek-na-wydzial=1",
            "--autorow=1",
            "--ile-ciaglych=1",
            "--ile-zwartych=1",
            "--zrodel=1",
            "--wydawcow=1",
            "--seed=1",
            "--yes-i-am-sure",
            f"--confirm-db={connection.settings_dict['NAME']}",
        )
    # nic nie stworzone (żadna jednostka top-level = dawny „wydział")
    assert Jednostka.objects.filter(parent__isnull=True).count() == 0


@pytest.mark.django_db
def test_command_aborts_without_flags_non_tty(fixtures_loaded, tmp_path):
    """Bez --yes-i-am-sure i bez TTY → SystemExit (pytest stdin non-tty)."""
    with pytest.raises(SystemExit):
        call_command(
            "create_demo_data",
            *BEZ_DODATKOW,
            "--wydzialow=1",
            "--jednostek-na-wydzial=1",
            "--autorow=1",
            "--ile-ciaglych=1",
            "--ile-zwartych=1",
            "--zrodel=1",
            "--wydawcow=1",
            "--seed=1",
        )
    assert Jednostka.objects.filter(parent__isnull=True).count() == 0


@pytest.mark.django_db
def test_command_aborts_wrong_db_name(fixtures_loaded):
    """--confirm-db != rzeczywista nazwa bazy → SystemExit."""
    with pytest.raises(SystemExit):
        call_command(
            "create_demo_data",
            *BEZ_DODATKOW,
            "--wydzialow=1",
            "--jednostek-na-wydzial=1",
            "--autorow=1",
            "--ile-ciaglych=1",
            "--ile-zwartych=1",
            "--zrodel=1",
            "--wydawcow=1",
            "--seed=1",
            "--yes-i-am-sure",
            "--confirm-db=zla_nazwa",
        )
    assert Jednostka.objects.filter(parent__isnull=True).count() == 0


@pytest.mark.django_db
def test_command_with_theme_and_streszczenia(fixtures_loaded, tmp_path):
    """Motyw trylogia + streszczenia 100% + bez prefiksu."""
    from model_bakery import baker

    from bpp.models import Jezyk, Wydawnictwo_Ciagle_Streszczenie

    if not Jezyk.objects.filter(nazwa__icontains="polski").exists():
        baker.make(Jezyk, nazwa="polski", skrot="pol.")

    manifest = tmp_path / "m.json"
    call_command(
        "create_demo_data",
        *BEZ_DODATKOW,
        "--motyw=trylogia",
        "--bez-prefiksu",
        "--procent-ze-streszczeniem=100",
        "--wydzialow=1",
        "--jednostek-na-wydzial=1",
        "--autorow=3",
        "--ile-ciaglych=3",
        "--ile-zwartych=3",
        "--zrodel=2",
        "--wydawcow=2",
        "--seed=1",
        f"--manifest-out={manifest}",
        "--batch-size=10",
        "--yes-i-am-sure",
        f"--confirm-db={connection.settings_dict['NAME']}",
    )
    # bez prefiksu: żadna jednostka nie zaczyna się od "Demo —"
    for j in Jednostka.objects.all():
        assert not j.nazwa.startswith("Demo —")
    # streszczenia powstały dla prac WC
    assert Wydawnictwo_Ciagle_Streszczenie.objects.count() == 3


@pytest.mark.django_db
def test_cleanup_removes_streszczenia(fixtures_loaded, tmp_path):
    from model_bakery import baker

    from bpp.models import Jezyk, Wydawnictwo_Ciagle_Streszczenie

    if not Jezyk.objects.filter(nazwa__icontains="polski").exists():
        baker.make(Jezyk, nazwa="polski", skrot="pol.")

    manifest = tmp_path / "m.json"
    call_command(
        "create_demo_data",
        *BEZ_DODATKOW,
        "--motyw=lalka",
        "--procent-ze-streszczeniem=100",
        "--wydzialow=1",
        "--jednostek-na-wydzial=1",
        "--autorow=3",
        "--ile-ciaglych=3",
        "--ile-zwartych=3",
        "--zrodel=2",
        "--wydawcow=2",
        "--seed=1",
        f"--manifest-out={manifest}",
        "--batch-size=10",
        "--yes-i-am-sure",
        f"--confirm-db={connection.settings_dict['NAME']}",
    )
    assert Wydawnictwo_Ciagle_Streszczenie.objects.count() == 3
    call_command(
        "cleanup_demo_data",
        f"--manifest={manifest}",
        "--yes-i-am-sure",
        f"--confirm-db={connection.settings_dict['NAME']}",
    )
    assert Wydawnictwo_Ciagle_Streszczenie.objects.count() == 0
    assert Wydawnictwo_Ciagle.objects.count() == 0
