"""Demo data a ewaluacja: rodzaje autorow, punktacja wg rozporzadzenia,
dyscypliny autorow publikacji, cache slotow, liczba N, cleanup."""

import io
import random
from collections import Counter
from decimal import Decimal

import pytest
from denorm import denorms
from denorm.models import DirtyInstance
from django.apps import apps
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.db import connection
from model_bakery import baker

from bpp.demo_data import ewaluacja
from bpp.demo_data.default_dyscypliny import seed_default_dyscypliny
from bpp.demo_data.generators.autorzy import create_autorzy
from bpp.demo_data.generators.dyscypliny import create_autor_dyscypliny
from bpp.demo_data.generators.jednostki import create_jednostki
from bpp.demo_data.generators.punktacja import (
    PROGI_CZASOPISM,
    PROGI_ZWARTE_HST,
    PUNKTY_SPOZA_WYKAZU,
)
from bpp.demo_data.generators.uczelnia import ensure_uczelnia
from bpp.demo_data.generators.wydzialy import create_wydzialy
from bpp.demo_data.manifest import Manifest
from bpp.demo_data.preflight import REQUIRED_DICTIONARIES
from bpp.demo_data.themes.registry import get_theme
from bpp.models import (
    Autor,
    Autor_Dyscyplina,
    Charakter_Formalny,
    Dyscyplina_Zrodla,
    Punktacja_Zrodla,
    Uczelnia,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Ciagle_Autor,
    Wydawnictwo_Zwarte,
    Wydawnictwo_Zwarte_Autor,
)
from bpp.models.abstract import ModelZPrzeliczaniemDyscyplin
from bpp.models.cache import Cache_Punktacja_Autora, Cache_Punktacja_Dyscypliny
from bpp.models.sloty.core import ISlot
from bpp.models.sloty.exceptions import CannotAdapt
from bpp.models.wydawca import Poziom_Wydawcy
from bpp.punktacja_sugestia import PROGI_ZWARTE
from bpp.tests.test_demo_data._flagi import BEZ_DODATKOW
from ewaluacja_liczba_n.models import (
    IloscUdzialowDlaAutoraZaCalosc,
    IloscUdzialowDlaAutoraZaRok,
    LiczbaNDlaUczelni,
)
from ewaluacja_metryki.models import MetrykaAutora

OD_ROKU, DO_ROKU = 2022, 2026


# Słownik z baseline; test transakcyjny na tym samym workerze go wymiata.
@pytest.mark.usefixtures(
    "rodzaj_autora_n", "rodzaj_autora_b", "rodzaj_autora_d", "rodzaj_autora_z"
)
@pytest.mark.django_db
def test_rodzaj_autora_proporcje(tmp_manifest_path):
    """~60% N, ~30% B, ~10% D; jeden rodzaj na autora we wszystkich latach."""
    seed_default_dyscypliny()
    theme = get_theme("realistyczny")
    m = Manifest(path=tmp_manifest_path, database="db", command_args={})
    u = ensure_uczelnia(m, theme=theme)
    kw = dict(theme=theme, manifest=m, batch_size=200, disable_progress=True)
    w = create_wydzialy(n=1, uczelnia=u, rng=random.Random(1), **kw)
    j = create_jednostki(
        per_wydzial=1, wydzialy=w, uczelnia=u, rng=random.Random(2), **kw
    )
    a = create_autorzy(n=400, jednostki=j, rng=random.Random(3), **kw)
    create_autor_dyscypliny(
        autorzy=a,
        lata=range(2022, 2026),
        procent_z_dyscyplina=100,
        procent_z_subdyscyplina=0,
        procent_zmiana_dyscypliny=0,
        manifest=m,
        rng=random.Random(42),
        batch_size=200,
        disable_progress=True,
    )

    rodzaje_autora = {}
    for autor_id, skrot in Autor_Dyscyplina.objects.values_list(
        "autor_id", "rodzaj_autora__skrot"
    ):
        rodzaje_autora.setdefault(autor_id, set()).add(skrot)
    assert all(len(s) == 1 for s in rodzaje_autora.values())

    licznik = Counter(next(iter(s)) for s in rodzaje_autora.values())
    assert set(licznik) == {"N", "B", "D"}
    n = len(rodzaje_autora)
    assert abs(licznik["N"] / n - 0.6) < 0.07
    assert abs(licznik["B"] / n - 0.3) < 0.07
    assert abs(licznik["D"] / n - 0.1) < 0.05
    # Wymiar etatu 1 × 100% → 1 udzial na rok:
    for ad in Autor_Dyscyplina.objects.all()[:20]:
        assert sum(u for _, u in ad.policz_udzialy()) == Decimal(1)


def _zapewnij_slowniki():
    """Słowniki wymagane przez preflight ``create_demo_data``. Zwykle są
    w baseline, ale test transakcyjny wcześniej na tym samym workerze xdist
    mógł je wyczyścić (TRUNCATE) — wtedy komenda kończy się SystemExit(1)."""
    for label, _ in REQUIRED_DICTIONARIES:
        model = apps.get_model(*label.split("."))
        if not model.objects.exists():
            baker.make(model)


def _create_demo(tmp_path, *extra, dodatki=BEZ_DODATKOW):
    _zapewnij_slowniki()
    manifest = tmp_path / "m.json"
    db_name = connection.settings_dict["NAME"]
    call_command(
        "create_demo_data",
        *dodatki,
        "--wydzialow=1",
        "--jednostek-na-wydzial=2",
        "--autorow=30",
        "--ile-ciaglych=60",
        "--ile-zwartych=40",
        "--zrodel=20",
        "--wydawcow=8",
        f"--od-roku={OD_ROKU}",
        f"--do-roku={DO_ROKU}",
        "--procent-z-dyscyplina=100",
        "--procent-z-subdyscyplina=20",
        "--procent-zmiana-dyscypliny=10",
        "--seed=7",
        f"--manifest-out={manifest}",
        "--batch-size=50",
        "--yes-i-am-sure",
        f"--confirm-db={db_name}",
        *extra,
    )
    return manifest


@pytest.fixture
def slowniki_demo(
    standard_data,
    rodzaj_autora_n,
    rodzaj_autora_b,
    rodzaj_autora_d,
    rodzaj_autora_z,
):
    """Prawdziwe słowniki dla generatora demo.

    Test transakcyjny (np. Playwright z live serverem) wcześniej na tym samym
    workerze xdist czyści tabele (TRUNCATE) — znikają charaktery formalne,
    typy KBN i rodzaje autora. Bez nich ``_zapewnij_slowniki`` wstawiał
    losowe wiersze, demo nie liczyło punktacji (0 prac w cache) ani liczby N,
    a testy padały zależnie od kolejności na CI.

    ``standard_data`` daje wariant testowy charakterów (z JSON-a) — artykuł
    nie ma tam ``charakter_ogolny``; w baseline ustawia go migracja danych,
    a generator demo wybiera po nim charaktery prac ciągłych."""
    from bpp import const

    Charakter_Formalny.objects.filter(skrot="AC").update(
        charakter_ogolny=const.CHARAKTER_OGOLNY_ARTYKUL,
        rodzaj_pbn=const.RODZAJ_PBN_ARTYKUL,
    )


@pytest.fixture
def demo(db, tmp_path, slowniki_demo):
    seed_default_dyscypliny()
    return _create_demo(tmp_path)


@pytest.fixture
def demo_bez_ewaluacji(db, tmp_path, slowniki_demo):
    """Te same dane, bez przeliczenia ewaluacji (~80% czasu generowania) — dla
    testów, które sprawdzają tylko to, co ustala sam generator (punkty prac,
    dyscypliny autorów), a nie sloty, liczbę N ani metryki."""
    seed_default_dyscypliny()
    return _create_demo(tmp_path, "--bez-ewaluacji")


def test_punkty_artykulow_rowne_punktacji_zrodla(demo_bez_ewaluacji):
    punktacja = {
        (z, r): p
        for z, r, p in Punktacja_Zrodla.objects.values_list(
            "zrodlo_id", "rok", "punkty_kbn"
        )
    }
    assert {int(p) for p in punktacja.values()} <= set(PROGI_CZASOPISM)
    assert Dyscyplina_Zrodla.objects.exists()

    for praca in Wydawnictwo_Ciagle.objects.all():
        oczekiwane = punktacja.get((praca.zrodlo_id, praca.rok), PUNKTY_SPOZA_WYKAZU)
        assert praca.punkty_kbn == oczekiwane
        assert praca.charakter_formalny.charakter_ogolny == "art"


def test_punkty_zwartych_wg_progow_wydawcy(demo_bez_ewaluacji):
    poziomy = {
        (w, r): p
        for w, r, p in Poziom_Wydawcy.objects.values_list("wydawca_id", "rok", "poziom")
    }
    assert set(poziomy.values()) <= {1, 2}

    rodzaje = Counter()
    for praca in Wydawnictwo_Zwarte.objects.all():
        poziom = poziomy.get((praca.wydawca_id, praca.rok), 0)
        if praca.wydawnictwo_nadrzedne_id is not None:
            rodzaj = "ROZ"
            assert praca.wydawca_id == praca.wydawnictwo_nadrzedne.wydawca_id
            assert praca.rok == praca.wydawnictwo_nadrzedne.rok
        elif praca.autorzy_set.filter(typ_odpowiedzialnosci__skrot="red.").exists():
            rodzaj = "RED"
        else:
            rodzaj = "KS"
        rodzaje[rodzaj] += 1
        assert praca.punkty_kbn in (
            PROGI_ZWARTE[poziom][rodzaj],
            PROGI_ZWARTE_HST[poziom][rodzaj],
        ), (praca, poziom, rodzaj)
    assert rodzaje["KS"] and rodzaje["ROZ"] and rodzaje["RED"]


def test_dyscypliny_autorow_publikacji(demo_bez_ewaluacji):
    ad = {
        (a, r): d
        for a, r, d in Autor_Dyscyplina.objects.values_list(
            "autor_id", "rok", "dyscyplina_naukowa_id"
        )
    }
    for model in (Wydawnictwo_Ciagle_Autor, Wydawnictwo_Zwarte_Autor):
        qs = model.objects.select_related("rekord")
        assert qs.exclude(dyscyplina_naukowa=None).exists()
        for wa in qs:
            assert wa.dyscyplina_naukowa_id == ad.get((wa.autor_id, wa.rekord.rok))
            assert wa.przypieta


def test_sloty_liczba_n_i_metryki(demo):
    # Kalkulator slotow dopasowuje (prawie) wszystkie prace demo:
    for model in (Wydawnictwo_Ciagle, Wydawnictwo_Zwarte):
        prace = list(model.objects.all())
        dopasowane = 0
        for praca in prace:
            try:
                ISlot(praca)
                dopasowane += 1
            except CannotAdapt:
                pass
        assert dopasowane / len(prace) > 0.9, model

    assert Cache_Punktacja_Dyscypliny.objects.exists()
    autorzy_z_punktami = (
        Cache_Punktacja_Autora.objects.filter(pkdaut__gt=0)
        .values("autor_id")
        .distinct()
        .count()
    )
    assert autorzy_z_punktami >= 10

    uczelnia = Uczelnia.objects.get()
    okresy = set(
        LiczbaNDlaUczelni.objects.filter(uczelnia=uczelnia).values_list(
            "okres__rok_od", "okres__rok_do"
        )
    )
    assert okresy == {(2022, 2025), (2026, 2030)}

    # ~1 udzial na autora na rok:
    for u in IloscUdzialowDlaAutoraZaRok.objects.all():
        assert u.ilosc_udzialow == Decimal(1)
    assert IloscUdzialowDlaAutoraZaCalosc.objects.exists()
    assert MetrykaAutora.objects.exists()


@pytest.mark.django_db
@pytest.mark.usefixtures("slowniki_demo")
def test_bez_ewaluacji(tmp_path):
    seed_default_dyscypliny()
    _create_demo(tmp_path, "--bez-ewaluacji")
    assert Wydawnictwo_Ciagle.objects.exists()
    assert not Cache_Punktacja_Autora.objects.exists()
    assert not LiczbaNDlaUczelni.objects.exists()


def test_cleanup_usuwa_dane_ewaluacji(demo):
    assert Cache_Punktacja_Dyscypliny.objects.exists()
    call_command(
        "cleanup_demo_data",
        f"--manifest={demo}",
        "--yes-i-am-sure",
        f"--confirm-db={connection.settings_dict['NAME']}",
    )
    assert not Autor.objects.exists()
    for model in (
        Punktacja_Zrodla,
        Dyscyplina_Zrodla,
        Poziom_Wydawcy,
        Cache_Punktacja_Autora,
        Cache_Punktacja_Dyscypliny,
        IloscUdzialowDlaAutoraZaRok,
        IloscUdzialowDlaAutoraZaCalosc,
        MetrykaAutora,
        LiczbaNDlaUczelni,
    ):
        assert not model.objects.exists(), model


@pytest.mark.django_db
@pytest.mark.usefixtures("slowniki_demo")
def test_cleanup_na_istniejacej_uczelni_przelicza_liczbe_n(tmp_path):
    """Uczelnia sprzed demo przezywa cleanup, a liczba N jest przeliczona
    bez autorow demo (nie zostaja wartosci z danymi demo)."""
    from django.contrib.sites.models import Site

    seed_default_dyscypliny()
    uczelnia = Uczelnia.objects.create(
        nazwa="Istniejąca",
        skrot="IST",
        site=Site.objects.get_or_create(domain="ist.local", defaults={"name": "IST"})[
            0
        ],
    )
    manifest = _create_demo(tmp_path)
    assert LiczbaNDlaUczelni.objects.filter(uczelnia=uczelnia).exists()

    call_command(
        "cleanup_demo_data",
        f"--manifest={manifest}",
        "--yes-i-am-sure",
        f"--confirm-db={connection.settings_dict['NAME']}",
    )
    assert Uczelnia.objects.filter(pk=uczelnia.pk).exists()
    assert not LiczbaNDlaUczelni.objects.filter(uczelnia=uczelnia).exists()
    assert not Punktacja_Zrodla.objects.exists()
    assert not Cache_Punktacja_Dyscypliny.objects.exists()


# --- punkty i sloty liczone raz -------------------------------------------

PUNKTY = "cached_punkty_dyscyplin"


def _znaczniki(model, pk=None):
    """Pola (`func_name`) oznaczone w kolejce denorm dla prac ``model``."""
    qs = DirtyInstance.objects.filter(
        content_type=ContentType.objects.get_for_model(model)
    )
    if pk is not None:
        qs = qs.filter(object_id=pk)
    return set(qs.values_list("object_id", "func_name"))


def _pola(model, pk):
    return {func_name for _, func_name in _znaczniki(model, pk)}


def _zawartosc_cache(prace=None):
    """Zawartość cache punktacji bez PK wierszy (``prace``: tylko te rekordy)."""
    wynik = Counter()
    for model in (Cache_Punktacja_Autora, Cache_Punktacja_Dyscypliny):
        pola = [f.attname for f in model._meta.fields if not f.primary_key]
        for wiersz in model.objects.values(*pola):
            if prace is None or tuple(wiersz["rekord_id"]) in prace:
                wynik[(model.__name__, repr(sorted(wiersz.items())))] += 1
    return wynik


@pytest.fixture
def licznik_przeliczen(monkeypatch):
    """Ile razy policzono punkty każdej pracy: (content_type, pk) → liczba."""
    licznik = Counter()
    oryginal = ModelZPrzeliczaniemDyscyplin.przelicz_punkty_dyscyplin

    def przelicz(self):
        ct = ContentType.objects.get_for_model(type(self))
        licznik[(ct.pk, self.pk)] += 1
        return oryginal(self)

    monkeypatch.setattr(
        ModelZPrzeliczaniemDyscyplin, "przelicz_punkty_dyscyplin", przelicz
    )
    return licznik


@pytest.fixture
def demo_z_dodatkami(db, tmp_path, slowniki_demo, licznik_przeliczen):
    """Mała skala, ale ze wszystkimi dodatkami — część z nich (lustro PBN,
    konferencje, celowe brudy) zmienia prace, czyli oznacza ich punkty."""
    seed_default_dyscypliny()
    _create_demo(
        tmp_path,
        "--autorow=12",
        "--ile-ciaglych=20",
        "--ile-zwartych=20",
        "--zrodel=6",
        "--wydawcow=4",
        "--dwudyscyplinowcow=2",
        dodatki=(),
    )


@pytest.fixture
def prace(db, tmp_path, slowniki_demo):
    """Prace demo sprzed etapu ewaluacji (sam rdzeń, bez przeliczeń)."""
    seed_default_dyscypliny()
    _create_demo(
        tmp_path,
        "--bez-ewaluacji",
        "--autorow=6",
        "--ile-ciaglych=8",
        "--ile-zwartych=4",
        "--zrodel=3",
        "--wydawcow=2",
        "--zgloszen=0",
        "--do-roku=2025",
    )
    return list(Wydawnictwo_Ciagle.objects.order_by("pk"))


def _przelicz(*prace):
    return ewaluacja.przelicz_punkty_prac(prace, desc="x", disable_progress=True)


def test_punkty_kazdej_pracy_liczone_raz(demo_z_dodatkami, licznik_przeliczen):
    policzone = set(licznik_przeliczen)
    assert len(policzone) >= 40
    assert set(licznik_przeliczen.values()) == {1}

    for model in (Wydawnictwo_Ciagle, Wydawnictwo_Zwarte):
        ct = ContentType.objects.get_for_model(model)
        oznaczone = {pk for pk, pole in _znaczniki(model) if pole == PUNKTY}
        assert not {(ct.pk, pk) for pk in oznaczone} & policzone
        # Opisy zostają do zwykłego flusha:
        assert "opis_bibliograficzny_cache" in {p for _, p in _znaczniki(model)}

    przed = _zawartosc_cache(policzone)
    assert przed
    denorms.flush()
    assert not DirtyInstance.objects.exists()
    assert {k: licznik_przeliczen[k] for k in policzone} == dict.fromkeys(policzone, 1)
    assert _zawartosc_cache(policzone) == przed


def test_wymuszone_przeliczenie_nie_zmienia_punktow(demo_z_dodatkami):
    denorms.flush()
    przed = _zawartosc_cache()
    pola = [PUNKTY, *ewaluacja.POLA_OPISU]
    modele = (Wydawnictwo_Ciagle, Wydawnictwo_Zwarte)
    stan = [list(m.objects.order_by("pk").values("pk", *pola)) for m in modele]
    assert przed

    for model in modele:
        denorms.rebuild_instances_of(model)
    denorms.flush()

    assert _zawartosc_cache() == przed
    assert stan == [list(m.objects.order_by("pk").values("pk", *pola)) for m in modele]


def test_zmiana_autora_pracy_znow_oznacza_punkty(prace):
    for model in (Wydawnictwo_Ciagle_Autor, Wydawnictwo_Zwarte_Autor):
        wa = model.objects.first()
        rekord = type(wa.rekord)
        _przelicz(wa.rekord)
        assert PUNKTY not in _pola(rekord, wa.rekord_id)

        model.objects.filter(pk=wa.pk).update(afiliuje=not wa.afiliuje)
        assert PUNKTY in _pola(rekord, wa.rekord_id)


def test_przelicz_punkty_kasuje_tylko_znacznik_punktow(prace):
    praca, inna = prace[:2]
    denorms.mark_dirty(praca, inna)  # znacznik całego obiektu (func_name = NULL)
    assert {None, PUNKTY, "slug"} <= _pola(Wydawnictwo_Ciagle, praca.pk)
    przed = _pola(Wydawnictwo_Ciagle, inna.pk)

    _przelicz(praca)

    po = _pola(Wydawnictwo_Ciagle, praca.pk)
    assert PUNKTY not in po
    # Znaczniki opisów zostają. Slug jest w ``denorm_always_skip`` i zależy
    # tylko od tytułu — jego znacznik może zniknąć już przy zapisie opisów.
    assert {None, *ewaluacja.POLA_OPISU} - {"slug"} <= po
    assert _pola(Wydawnictwo_Ciagle, inna.pk) == przed
    assert PUNKTY in przed


def test_zmiana_w_trakcie_liczenia_zostawia_znacznik(prace, monkeypatch):
    """Znacznik znika PRZED liczeniem — zmiana autora w trakcie liczenia
    (punkty policzone ze starego stanu) zostawia nowy."""
    oryginal = Wydawnictwo_Ciagle.przelicz_punkty_dyscyplin

    def przelicz(self):
        wynik = oryginal(self)
        wa = self.autorzy_set.first()
        self.autorzy_set.filter(pk=wa.pk).update(afiliuje=not wa.afiliuje)
        return wynik

    monkeypatch.setattr(Wydawnictwo_Ciagle, "przelicz_punkty_dyscyplin", przelicz)
    _przelicz(prace[0])
    assert PUNKTY in _pola(Wydawnictwo_Ciagle, prace[0].pk)


def test_przelicz_punkty_czyta_prace_z_bazy(prace):
    """Dodatki zmieniają prace update()-em; liczymy stan z bazy, nie obiekt
    trzymany w pamięci przez generator."""
    praca = next(p for p in prace if _przelicz(p))
    Wydawnictwo_Ciagle.objects.filter(pk=praca.pk).update(punkty_kbn=0)
    assert _przelicz(praca) == 0


def test_retry_owija_cala_transakcje(prace, monkeypatch):
    """Dekorator retry nic nie robi wewnątrz atomic() — musi dostać funkcję,
    która dopiero otwiera transakcję."""
    wywolania = []

    def retry_write(func, *args):
        wywolania.append((func, args))
        return func(*args)

    monkeypatch.setattr(ewaluacja, "retry_write", retry_write)
    _przelicz(prace[0])
    assert wywolania == [
        (ewaluacja._przelicz_punkty_pracy, (Wydawnictwo_Ciagle, prace[0].pk))
    ]


@pytest.mark.django_db
@pytest.mark.parametrize("bez_metryk", [True, False])
def test_cleanup_przelicza_metryki_tylko_gdy_liczylo_je_demo(
    tmp_manifest_path, monkeypatch, bez_metryk
):
    from ewaluacja_common.models import OkresEwaluacji

    metryki = []
    monkeypatch.setattr(
        "ewaluacja_metryki.utils.generuj_metryki", lambda **kw: metryki.append(kw)
    )
    uczelnia = baker.make(Uczelnia)
    okres = OkresEwaluacji.objects.first() or baker.make(OkresEwaluacji)
    m = Manifest(path=tmp_manifest_path, database="db", command_args={})
    m.append(
        "ewaluacja",
        [],
        extra={
            "uczelnia": uczelnia.pk,
            "okresy": [okres.pk],
            "bez_metryk": bez_metryk,
        },
    )
    ewaluacja.przelicz_liczbe_n_po_cleanup(m, io.StringIO())
    assert bool(metryki) is not bez_metryk
