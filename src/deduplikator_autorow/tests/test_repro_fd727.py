"""FD#727: deduplikator wykorzystuje przypisanie autorów w PBN.

Dane UAFM: Anna Białoń-Janusz ma w BPP dwa rekordy. Główny ma ORCID i osobę
z POL-on w PBN; drugi powstał przy imporcie publikacji z PBN z pustego
rekordu osoby, który PBN założył, gdy nie rozpoznał autorki. Później w PBN
publikację przypięto do właściwej osoby, a w BPP została pod duplikatem.
Deduplikator pokazywał tę parę z pewnością 67% — teraz rozpoznaje, że PBN
przypisuje pracę duplikatu głównemu autorowi, i daje 100%.
"""

import pytest
from model_bakery import baker

from deduplikator_autorow.tasks import MIN_CONFIDENCE_TO_STORE, normalize_confidence
from deduplikator_autorow.utils.analysis import PBN_POTWIERDZA, analiza_duplikatow
from deduplikator_autorow.utils.reason_display import enrich_reason
from pbn_api.models import OsobaZInstytucji, Publication, Scientist

pytestmark = pytest.mark.django_db

UID_GLOWNEGO = "5ebee2be752340254fc43dd3"
UID_PUSTEJ_OSOBY = "69f1cc332ce0c46128f2bdc0"
UID_PUBLIKACJI = "69f1cc332ce0c46128f2bdbe"


def _publikacja(*uid_osob, mongo_id=UID_PUBLIKACJI):
    autorzy = {uid: {"name": "Anna", "lastName": "Białoń-Janusz"} for uid in uid_osob}
    return Publication.objects.create(
        mongoId=mongo_id,
        status="ACTIVE",
        versions=[
            {
                "current": False,
                "object": {"title": "Palliative care", "authors": {}},
            },
            {
                "current": True,
                "object": {"title": "Palliative care", "authors": autorzy},
            },
        ],
    )


@pytest.fixture
def glowny(autor_maker):
    autor = autor_maker(imiona="Anna", nazwisko="Białoń-Janusz", tytul="mgr")
    autor.orcid = "0000-0003-2118-3304"
    autor.pbn_uid = baker.make(Scientist, pk=UID_GLOWNEGO)
    autor.save()
    return autor


@pytest.fixture
def osoba(glowny):
    return baker.make(OsobaZInstytucji, personId=glowny.pbn_uid)


@pytest.fixture
def duplikat(autor_maker):
    autor = autor_maker(imiona="Anna", nazwisko="Białoń-Janusz", tytul="brak")
    autor.pbn_uid = baker.make(Scientist, pk=UID_PUSTEJ_OSOBY)
    autor.save()
    return autor


@pytest.fixture
def praca_duplikatu(wydawnictwo_ciagle, duplikat, jednostka):
    wydawnictwo_ciagle.dodaj_autora(duplikat, jednostka)
    return wydawnictwo_ciagle


def _analiza(osoba, duplikat):
    wynik = analiza_duplikatow(osoba)
    return next(a for a in wynik["analiza"] if a["autor"].pk == duplikat.pk)


def _powody_pbn(analiza):
    return [p for p in analiza["powody_podobienstwa"] if PBN_POTWIERDZA in p]


def test_pbn_przypisuje_prace_duplikatu_glownemu_autorowi(
    osoba, duplikat, praca_duplikatu
):
    praca_duplikatu.pbn_uid = _publikacja(UID_GLOWNEGO)
    praca_duplikatu.save()

    analiza = _analiza(osoba, duplikat)

    assert _powody_pbn(analiza) == [
        "PBN potwierdza: praca duplikatu przypisana w PBN do głównego autora "
        "(1 z 1 prac w PBN) - to ten sam autor"
    ]
    assert normalize_confidence(analiza["pewnosc"]) == 1.0
    assert enrich_reason(_powody_pbn(analiza)[0])["tone"] == "match"


def test_bez_odpowiednika_w_pbn_bez_premii(osoba, duplikat, praca_duplikatu):
    analiza = _analiza(osoba, duplikat)

    assert _powody_pbn(analiza) == []
    assert normalize_confidence(analiza["pewnosc"]) < 1.0


def test_pbn_wskazuje_osobe_duplikatu_bez_premii(osoba, duplikat, praca_duplikatu):
    """PBN wciąż ma pracę pod pustym rekordem osoby — nic nie potwierdza."""
    praca_duplikatu.pbn_uid = _publikacja(UID_PUSTEJ_OSOBY)
    praca_duplikatu.save()

    assert _powody_pbn(_analiza(osoba, duplikat)) == []


def test_sprzeczna_druga_praca_wyklucza_premie(
    osoba, duplikat, praca_duplikatu, wydawnictwo_zwarte, jednostka
):
    praca_duplikatu.pbn_uid = _publikacja(UID_GLOWNEGO)
    praca_duplikatu.save()
    wydawnictwo_zwarte.dodaj_autora(duplikat, jednostka)
    wydawnictwo_zwarte.pbn_uid = _publikacja(
        UID_PUSTEJ_OSOBY, mongo_id="69f1cc332ce0c46128f2bd00"
    )
    wydawnictwo_zwarte.save()

    assert _powody_pbn(_analiza(osoba, duplikat)) == []


def test_glowny_tez_autorem_tej_pracy_bez_premii(
    glowny, osoba, duplikat, praca_duplikatu, jednostka
):
    """Dwie osoby o tym samym nazwisku w jednej pracy — PBN nie rozstrzyga,
    która z nich to duplikat."""
    praca_duplikatu.dodaj_autora(glowny, jednostka)
    praca_duplikatu.pbn_uid = _publikacja(UID_GLOWNEGO)
    praca_duplikatu.save()

    assert _powody_pbn(_analiza(osoba, duplikat)) == []


def test_duplikat_bez_osoby_w_pbn_bez_premii(osoba, duplikat, praca_duplikatu):
    """Bez identyfikatora osoby duplikatu nie wiadomo, czy PBN nie wymienia
    go w tej pracy pod innym rekordem — PBN niczego nie potwierdza."""
    duplikat.pbn_uid = None
    duplikat.save()
    praca_duplikatu.pbn_uid = _publikacja(UID_GLOWNEGO)
    praca_duplikatu.save()

    assert _powody_pbn(_analiza(osoba, duplikat)) == []


def test_rozne_orcid_wykluczaja_premie(osoba, duplikat, praca_duplikatu):
    duplikat.orcid = "0000-0002-1825-0097"
    duplikat.save()
    praca_duplikatu.pbn_uid = _publikacja(UID_GLOWNEGO)
    praca_duplikatu.save()

    assert _powody_pbn(_analiza(osoba, duplikat)) == []


def test_rozna_plec_wyklucza_premie(glowny, osoba, duplikat, praca_duplikatu):
    """Praca przypięta w PBN krewnemu o tym samym nazwisku (Maria/Marian
    przechodzą test imion): pewnie różna płeć zeruje premię PBN, para
    dostaje ocenę jak przed premią i nie trafia do kandydatów."""
    glowny.imiona = "Maria"
    glowny.save()
    duplikat.imiona = "Marian"
    duplikat.save()
    bez_pbn = _analiza(osoba, duplikat)["pewnosc"]

    praca_duplikatu.pbn_uid = _publikacja(UID_GLOWNEGO)
    praca_duplikatu.save()
    analiza = _analiza(osoba, duplikat)

    assert _powody_pbn(analiza) == []
    assert any("RÓŻNA PŁEĆ" in p for p in analiza["powody_podobienstwa"])
    assert analiza["pewnosc"] == bez_pbn
    assert analiza["pewnosc"] < MIN_CONFIDENCE_TO_STORE


@pytest.mark.parametrize("imiona", ["Anna Maria", "A."])
def test_ta_sama_lub_nieznana_plec_premia_zostaje(
    osoba, duplikat, praca_duplikatu, imiona
):
    duplikat.imiona = imiona
    duplikat.save()
    praca_duplikatu.pbn_uid = _publikacja(UID_GLOWNEGO)
    praca_duplikatu.save()

    analiza = _analiza(osoba, duplikat)

    assert len(_powody_pbn(analiza)) == 1
    assert normalize_confidence(analiza["pewnosc"]) == 1.0


def test_identyfikatory_osob_z_listy_i_slownika():
    publikacja = Publication.objects.create(
        mongoId="69f1cc332ce0c46128f2bd01",
        status="ACTIVE",
        versions=[
            {
                "current": True,
                "object": {
                    "authors": [{"id": "a1"}, {"personId": "a2"}, {"name": "X"}],
                    "editors": {"e1": {"lastName": "Y"}},
                },
            }
        ],
    )

    assert publikacja.identyfikatory_osob == {"a1", "a2", "e1"}
