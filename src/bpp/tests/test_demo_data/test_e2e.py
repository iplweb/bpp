"""E2E smoke: srednia skala — 2 wydz., 3 jedn., 20 aut., 30 prac."""

from dataclasses import replace

import pytest
from django.apps import apps
from django.core.management import call_command
from django.db import connection
from model_bakery import baker

from bpp.demo_data.preflight import REQUIRED_DICTIONARIES
from bpp.demo_data.themes.registry import THEMES
from bpp.models import (
    Autor,
    Autor_Dyscyplina,
    Jednostka,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Ciagle_Autor,
    Wydawnictwo_Zwarte,
    Wydawnictwo_Zwarte_Autor,
)
from bpp.tests.test_demo_data._flagi import BEZ_DODATKOW


@pytest.fixture
def fixtures_loaded(db):
    """Loaduje minimalny zestaw slownikow dla preflight."""
    for label, _ in REQUIRED_DICTIONARIES:
        app_label, model_name = label.split(".")
        model = apps.get_model(app_label, model_name)
        if not model.objects.exists():
            baker.make(model)


@pytest.mark.django_db
def test_e2e_medium_scale(fixtures_loaded, tmp_path):
    """E2E srednia skala: 2 wydz × 3 jedn × 20 aut × 30 WC × 30 WZ × 3 lata."""
    manifest = tmp_path / "m.json"
    db_name = connection.settings_dict["NAME"]
    call_command(
        "create_demo_data",
        *BEZ_DODATKOW,
        "--wydzialow=2",
        "--jednostek-na-wydzial=3",
        "--autorow=20",
        "--ile-ciaglych=30",
        "--ile-zwartych=30",
        "--zrodel=10",
        "--wydawcow=5",
        "--od-roku=2020",
        "--do-roku=2022",
        "--procent-z-dyscyplina=100",
        "--procent-z-subdyscyplina=30",
        "--procent-zmiana-dyscypliny=20",
        "--seed=42",
        f"--manifest-out={manifest}",
        "--batch-size=10",
        "--yes-i-am-sure",
        f"--confirm-db={db_name}",
    )
    # Faza C (#438): 2 wydziały-rooty (top-level) + 6 jednostek-dzieci = 8.
    assert Jednostka.objects.count() == 8
    assert Jednostka.objects.filter(parent__isnull=True).count() == 2
    assert Autor.objects.count() == 20
    # 100% z dyscyplina, 3 lata, 20 autorow → 60 rekordow dyscyplin
    assert Autor_Dyscyplina.objects.count() == 60
    assert Wydawnictwo_Ciagle.objects.count() == 30
    # WZ count >= 30 because of nadrzedne (procent_rozdzialy=20 default,
    # n_rozdzialow=6, n_nadrzednych=max(1, 6//5)=1, total=31)
    assert Wydawnictwo_Zwarte.objects.count() >= 30
    # Powiazania (kazda praca 1–8 autorow → min 60, max 480)
    assert Wydawnictwo_Ciagle_Autor.objects.count() >= 30
    assert Wydawnictwo_Zwarte_Autor.objects.count() >= 30


@pytest.mark.django_db
def test_e2e_maly_motyw_wymusza_cyklowanie_nazw(fixtures_loaded, tmp_path, monkeypatch):
    """E2E dla motywu z MAŁĄ pulą (trylogia przycięta do 6 dziedzin wydziału
    i 7×8=56 kombinacji jednostek) przy skali, która wymusza cyklowanie obu pul:
    8 wydziałów (>6) i 8×8=64 jednostek (>56).

    Regresja: dawniej ``wydzial_nazwy`` i losowa kompozycja jednostek
    tworzyły duplikaty → IntegrityError na ``bpp_wydzial_nazwa_key`` /
    ``bpp_jednostka_nazwa_key``. Cała komenda musi przejść i utworzyć
    globalnie unikalne nazwy."""
    pelny = THEMES["trylogia"]
    maly = replace(
        pelny,
        wydzial_dziedziny=pelny.wydzial_dziedziny[:6],
        jednostka_dziedziny=pelny.jednostka_dziedziny[:8],
    )
    monkeypatch.setitem(THEMES, "trylogia", maly)
    manifest = tmp_path / "m.json"
    db_name = connection.settings_dict["NAME"]
    call_command(
        "create_demo_data",
        *BEZ_DODATKOW,
        "--motyw=trylogia",
        "--wydzialow=8",
        "--jednostek-na-wydzial=8",
        "--autorow=15",
        "--ile-ciaglych=10",
        "--ile-zwartych=10",
        "--zrodel=8",
        "--wydawcow=5",
        "--od-roku=2021",
        "--do-roku=2022",
        "--procent-z-dyscyplina=80",
        "--procent-z-subdyscyplina=20",
        "--procent-zmiana-dyscypliny=10",
        "--seed=7",
        f"--manifest-out={manifest}",
        "--batch-size=10",
        "--yes-i-am-sure",
        f"--confirm-db={db_name}",
    )
    # Faza C (#438): „wydział" to jednostka TOP-LEVEL (parent IS NULL); nie ma
    # osobnego modelu ani węzłów-luster. 8 rootów + 8 wydz × 8 jedn = 64 dzieci.
    wydzialy = Jednostka.objects.filter(parent__isnull=True)
    realne = Jednostka.objects.filter(parent__isnull=False)
    assert wydzialy.count() == 8
    assert realne.count() == 64
    # Nazwy globalnie unikalne — inaczej bulk_create by nie przeszedł.
    assert wydzialy.values("nazwa").distinct().count() == 8
    assert realne.values("nazwa").distinct().count() == 64
    assert Autor.objects.count() == 15
