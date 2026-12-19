"""FD 745: deduplikator autorów po angielsku.

Strona główna, komunikaty widoków, teksty dla skryptu strony i powody
podobieństwa (zapisane po polsku przez skanowanie) mają się wyświetlać po
angielsku po przełączeniu języka, a wersja polska ma zostać bez zmian.
"""

import json
import re

import pytest
from django.conf import settings
from django.contrib.auth.models import Group
from django.contrib.messages import get_messages
from django.urls import reverse
from django.utils import timezone, translation
from model_bakery import baker

from bpp.const import GR_WPROWADZANIE_DANYCH
from deduplikator_autorow.models import DuplicateCandidate, DuplicateScanRun
from deduplikator_autorow.utils.reason_display import (
    _WZORCE_POWODOW,
    enrich_reason,
    przetlumacz_powod,
)

URL = "deduplikator_autorow:duplicate_authors"

POWOD_LATA = "wspólne lata publikacji: [2020, 2021]"
POWOD_PLEC = (
    "RÓŻNA PŁEĆ: główny autor to kobieta (Anna), duplikat to mężczyzna "
    "(Jan) - NIE MOGĄ być tą samą osobą"
)


@pytest.fixture
def auth_client(client, db):
    user = baker.make("bpp.BppUser", is_active=True)
    grp, _ = Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)
    user.groups.add(grp)
    client.force_login(user)
    return client


@pytest.fixture
def skan_z_kandydatem(db):
    skan = DuplicateScanRun.objects.create(
        status=DuplicateScanRun.Status.COMPLETED,
        finished_at=timezone.now(),
    )
    glowny = baker.make("bpp.Autor", nazwisko="Mainowski", imiona="Adam")
    for procent in (0.8, 0.3):
        DuplicateCandidate.objects.create(
            scan_run=skan,
            main_autor=glowny,
            duplicate_autor=baker.make(
                "bpp.Autor", nazwisko="Mainowski", imiona="Adam"
            ),
            confidence_score=int(procent * 100),
            confidence_percent=procent,
            main_autor_name="Mainowski Adam",
            duplicate_autor_name="Mainowski Adam",
            scan_mode="pbn",
            reasons=["identyczne nazwisko", POWOD_LATA],
        )
    return skan


def _pobierz(client, jezyk, url=None):
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = jezyk
    odpowiedz = client.get(url or reverse(URL))
    assert odpowiedz.status_code == 200
    return odpowiedz


def _widoczne(odpowiedz):
    """Treść strony bez komentarzy HTML (te są dla programistów, po polsku)."""
    return re.sub(r"<!--.*?-->", "", odpowiedz.content.decode("utf-8"), flags=re.S)


def _teksty_js(odpowiedz):
    tresc = odpowiedz.content.decode("utf-8")
    znacznik = '<script id="deduplikator-teksty" type="application/json">'
    poczatek = tresc.index(znacznik) + len(znacznik)
    koniec = tresc.index("</script>", poczatek)
    return json.loads(tresc[poczatek:koniec])


@pytest.mark.django_db
def test_strona_bez_skanu_po_angielsku(auth_client):
    tresc = _widoczne(_pobierz(auth_client, "en"))

    assert "Author deduplicator" in tresc
    assert "Start duplicate scan" in tresc
    assert "Download duplicates as XLSX" in tresc
    assert "Ignored authors" in tresc

    for polski in (
        "Uruchom skanowanie duplikatów",
        "Skanowanie duplikatów",
        "Brak wyników skanowania",
        "Pobierz XLSX duplikatów",
        "Ignorowani autorzy",
        "Brak ignorowanych autorów",
    ):
        assert polski not in tresc, polski


@pytest.mark.django_db
def test_strona_z_kandydatami_po_angielsku(auth_client, skan_z_kandydatem):
    odpowiedz = _pobierz(auth_client, "en")
    tresc = _widoczne(odpowiedz)

    for angielski in (
        "Main author record",
        "Possible duplicates",
        "Reasons for similarity:",
        "identical surname",
        "common publication years: [2020, 2021]",
        "Merge all automatically",
        "Not a duplicate of the main author",
        "Merge without changing disciplines",
        "Open in the editing module",
        "2 duplicates to review",
        "Completed",
    ):
        assert angielski in tresc, angielski

    for polski in (
        "Główny rekord autora",
        "Możliwe duplikaty",
        "Powody podobieństwa",
        "identyczne nazwisko",
        "wspólne lata publikacji",
        "Scal wszystkie automatycznie",
        "Nie jest duplikatem głównego autora",
        "Otwórz w redagowaniu",
        "do sprawdzenia",
        "Zakończone",
    ):
        assert polski not in tresc, polski

    teksty = _teksty_js(odpowiedz)
    assert teksty["mozliwe_duplikaty"] == "Possible duplicates"
    assert teksty["potwierdz_usuniecie"].startswith("Are you sure")


@pytest.mark.django_db
def test_strona_z_kandydatami_po_polsku(auth_client, skan_z_kandydatem):
    odpowiedz = _pobierz(auth_client, "pl")
    tresc = _widoczne(odpowiedz)

    for polski in (
        "Główny rekord autora",
        "Możliwe duplikaty",
        "Powody podobieństwa:",
        "identyczne nazwisko",
        POWOD_LATA,
        "Scal wszystkie automatycznie",
        "Nie jest duplikatem głównego autora",
        "Zakończone",
    ):
        assert polski in tresc, polski
    assert "Main author record" not in tresc

    teksty = _teksty_js(odpowiedz)
    assert teksty["mozliwe_duplikaty"] == "Możliwe duplikaty"


@pytest.mark.django_db
def test_komunikat_widoku_po_angielsku(auth_client, db):
    DuplicateScanRun.objects.create(
        status=DuplicateScanRun.Status.COMPLETED, finished_at=timezone.now()
    )
    odpowiedz = _pobierz(auth_client, "en")
    komunikaty = [str(m) for m in get_messages(odpowiedz.wsgi_request)]
    assert any("No duplicates to review" in k for k in komunikaty), komunikaty


@pytest.mark.django_db
def test_odpowiedz_json_po_angielsku(auth_client):
    auth_client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
    odpowiedz = auth_client.post(
        reverse("deduplikator_autorow:mark_non_duplicate"),
        {"scientist_pk": "999999"},
        HTTP_X_REQUESTED_WITH="XMLHttpRequest",
    )
    assert odpowiedz.status_code == 404
    assert odpowiedz.json()["message"] == "No author found with the given ID."


def test_powod_tlumaczony_przy_wyswietlaniu():
    with translation.override("en"):
        assert przetlumacz_powod(POWOD_LATA) == (
            "common publication years: [2020, 2021]"
        )
        assert przetlumacz_powod(POWOD_PLEC) == (
            "DIFFERENT GENDER: the main author is a woman (Anna), the duplicate "
            "is a man (Jan) - they CANNOT be the same person"
        )
        # Ikona i ton dobierane po polskim oryginale.
        chip = enrich_reason("identyczny ORCID - to ten sam autor")
        assert chip["text"] == "identical ORCID - the same author"
        assert chip["tone"] == "match"


def test_powod_po_polsku_bez_zmian():
    with translation.override("pl"):
        assert przetlumacz_powod(POWOD_LATA) == POWOD_LATA
        assert przetlumacz_powod(POWOD_PLEC) == POWOD_PLEC
        assert przetlumacz_powod("nieznany powód") == "nieznany powód"


@pytest.mark.parametrize(
    "powod",
    [
        "mało publikacji (3) - prawdopodobny duplikat",
        "brak ORCID u kandydata - prawdopodobny duplikat",
        "podobne nazwisko (zawieranie)",
        "wykryto pełną zamianę imienia z nazwiskiem ('Jan Kowal' ↔ 'Kowal Jan')",
        "bliskie lata publikacji (różnica 2 lat) - prawdopodobny duplikat",
        "duża odległość lat publikacji (9)",
        "odrzucono: zupełnie różne imiona ('jan' vs 'anna') — to różni autorzy",
        "PBN potwierdza: praca duplikatu przypisana w PBN do głównego autora "
        "(2 z 3 prac w PBN) - to ten sam autor",
    ],
)
def test_wzorce_pasuja_do_powodow_ze_skanowania(powod):
    """Każdy tekst ze skanowania ma swój wzorzec (inaczej zostałby po polsku)."""
    from deduplikator_autorow.utils.reason_display import _REGEXY_POWODOW

    assert any(regex.fullmatch(powod) for regex, _msgid in _REGEXY_POWODOW)
    assert len(_WZORCE_POWODOW) == len(set(_WZORCE_POWODOW))
