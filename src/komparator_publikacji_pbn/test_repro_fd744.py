"""FD#744: strzałka „← ustaw” w komparatorze publikacji PBN zapisuje
dokładnie to, co redaktor widzi w tabeli różnic.

BYŁO:

1. tabela pokazywała różnice z przeliczenia, a strzałka liczyła wartości
   z aktualnego rekordu — ręczna poprawka zrobiona po przeliczeniu mogła
   zostać nadpisana wartością z PBN,
2. tabela porównywała bieżącą wersję publikacji z PBN, a strzałka brała
   wersję domyślną „Wzbogać z PBN” (np. przypiętą na profilu instytucji),
3. strzałka przy jednej różnicy pola o kilku wierszach (ISSN i e-ISSN,
   kilka streszczeń) przenosiła wszystkie wiersze tego pola.
"""

import pytest
from django.contrib.admin.models import LogEntry
from model_bakery import baker

from bpp.models import Wydawnictwo_Ciagle
from importer_publikacji.tests.test_fd518_wersje_pbn import _przypnij
from komparator_publikacji_pbn import core
from komparator_publikacji_pbn.models import RoznicaPublikacjiPBN
from pbn_api.models import Publication

URL = "/komparator-publikacji-pbn/2022-2025/"
URL_USTAW = "/komparator-publikacji-pbn/2022-2025/ustaw-w-bpp/"

HASH_BIEZACA = "11111111-1111-4111-8111-111111111111"
HASH_PRZYPIETA = "22222222-2222-4222-8222-222222222222"


def _praca(uczelnia, versions, **pola):
    pbn = baker.make(
        Publication,
        mongoId="pbn-fd744",
        title=versions[0]["object"].get("title", ""),
        year=2023,
        status="ACTIVE",
        versions=versions,
    )
    praca = baker.make(Wydawnictwo_Ciagle, rok=2023, pbn_uid=pbn, **pola)
    # Autor z jednostki tej uczelni — inaczej praca znika z listy (FD#720).
    baker.make(
        "bpp.Wydawnictwo_Ciagle_Autor",
        rekord=praca,
        jednostka=baker.make("bpp.Jednostka", uczelnia=uczelnia),
    )
    return praca


def _roznica(response, pole):
    for porownanie in response.context["comparisons"]:
        for roznica in porownanie["differences"]:
            if roznica["field"] == pole:
                return roznica
    raise AssertionError(f"brak różnicy „{pole}”")


def _ustaw(client, praca, roznica, akcja="strzalka"):
    strzalka = roznica[akcja]
    return client.post(
        URL_USTAW,
        {
            "akcja": akcja,
            "typ": "ciagle",
            "rekord": praca.pk,
            "klucz": roznica["key"],
            "wiersz": strzalka["wiersz"],
            "wersja": strzalka["wersja"],
            "przebieg": strzalka["przebieg"],
            "zrodlo_id": strzalka["zrodlo_id"],
            "pole": strzalka["wybory"],
        },
    )


@pytest.mark.django_db
def test_rekord_poprawiony_po_przeliczeniu_bez_strzalki(admin_client, uczelnia):
    """Problem 1: tabela pokazuje wartość z przeliczenia; rekord poprawiony
    później ręcznie nie dostaje strzałki, która nadpisałaby poprawkę."""
    praca = _praca(
        uczelnia,
        [{"current": True, "object": {"title": "Tytuł w PBN", "year": 2023}}],
        tytul_oryginalny="Tytuł w BPP",
    )
    core.przelicz()
    Wydawnictwo_Ciagle.objects.filter(pk=praca.pk).update(
        tytul_oryginalny="Poprawione ręcznie"
    )

    res = admin_client.get(URL)

    roznica = _roznica(res, "Tytuł")
    assert "strzalka" not in roznica
    # Nieaktualnych wartości nie pokazujemy — tylko komunikat zamiast tabeli.
    (porownanie,) = res.context["comparisons"]
    assert porownanie["nieaktualne"] == (
        "Rekord zmieniony po przeliczeniu, sprawdź porównanie."
    )
    html = res.content.decode()
    assert "Rekord zmieniony po przeliczeniu, sprawdź porównanie." in html
    assert "Tytuł w BPP" not in html
    assert "Tytuł w PBN" not in html


@pytest.mark.django_db
def test_strzalka_bierze_wersje_z_tabeli_nie_przypieta(admin_client, uczelnia):
    """Problem 2: tabela porównuje bieżącą wersję z PBN; strzałka zapisuje
    wartość z tej samej wersji, choć na profilu instytucji przypięta jest
    inna."""
    praca = _praca(
        uczelnia,
        [
            {
                "current": True,
                "versionHash": HASH_BIEZACA,
                "object": {"title": "Tytuł bieżący", "year": 2023},
            },
            {
                "current": False,
                "versionHash": HASH_PRZYPIETA,
                "object": {"title": "Tytuł przypięty", "year": 2023},
            },
        ],
        tytul_oryginalny="Tytuł w BPP",
    )
    _przypnij(uczelnia, praca.pbn_uid, HASH_PRZYPIETA)
    core.przelicz()

    roznica = _roznica(admin_client.get(URL), "Tytuł")
    assert roznica["pbn_value"] == "Tytuł bieżący"
    assert "Tytuł bieżący" in roznica["strzalka"]["opis"]

    _ustaw(admin_client, praca, roznica)

    praca.refresh_from_db()
    assert praca.tytul_oryginalny == "Tytuł bieżący"


@pytest.mark.django_db
def test_strzalka_przenosi_tylko_kliknieta_roznice(admin_client, uczelnia):
    """Problem 3: ISSN i e-ISSN to dwie różnice pola „ISSN” — strzałka przy
    ISSN zapisuje tylko ISSN, e-ISSN zostaje z własną strzałką."""
    praca = _praca(
        uczelnia,
        [
            {
                "current": True,
                "object": {
                    "title": "Ta sama",
                    "year": 2023,
                    "journal": {"issn": "1234-5678", "eissn": "8765-4321"},
                },
            }
        ],
        tytul_oryginalny="Ta sama",
        issn="",
        e_issn="",
    )
    core.przelicz()

    roznica = _roznica(admin_client.get(URL + "?fields=issn"), "ISSN")
    assert len(roznica["strzalka"]["wybory"]) == 1
    _ustaw(admin_client, praca, roznica)

    praca.refresh_from_db()
    assert praca.issn == "1234-5678"
    assert praca.e_issn == ""
    wiersz = RoznicaPublikacjiPBN.objects.get(rekord_id=praca.pk)
    ustawione = {
        r["field"]: r.get("ustawiono", False)
        for r in wiersz.roznice
        if r["key"] == "issn"
    }
    assert ustawione == {"ISSN": True, "e-ISSN": False}
    # Kolumna „Wartość w BPP” pokazuje wartość po zapisie, nie sprzed niego.
    wartosci = {
        r["field"]: (r.get("bpp_value_przed"), r["bpp_value"])
        for r in wiersz.roznice
        if r["key"] == "issn"
    }
    # Po zapisie: stara wartość (przekreślona w tabeli) i nowa.
    assert wartosci == {"ISSN": ("", "1234-5678"), "e-ISSN": (None, "")}
    res = admin_client.get(URL + "?fields=issn")
    assert "strzalka" in _roznica(res, "e-ISSN")


@pytest.mark.django_db
def test_puste_pole_w_pbn_usun_w_bpp(admin_client, uczelnia):
    """e-ISSN pusty w PBN, a wypełniony w BPP: bez strzałki i bez mylącego
    „różni się tylko zapis”, za to z przyciskiem „usuń w BPP”, który czyści
    pole (z wpisem w historii) i zostawia „✓ usunięto”."""
    praca = _praca(
        uczelnia,
        [
            {
                "current": True,
                "object": {
                    "title": "Ta sama",
                    "year": 2023,
                    "journal": {"issn": "1234-5678"},
                },
            }
        ],
        tytul_oryginalny="Ta sama",
        issn="",
        e_issn="8765-4321",
    )
    core.przelicz()

    res = admin_client.get(URL + "?fields=issn")
    assert "strzalka" in _roznica(res, "ISSN")
    e_issn = _roznica(res, "e-ISSN")
    assert "strzalka" not in e_issn
    assert "Różni się tylko zapis" not in e_issn.get("bez_strzalki", "")
    # Zamiast ręcznego usuwania — przycisk „usuń w BPP”.
    assert "usun" in e_issn
    assert "usuń w BPP" in res.content.decode()

    _ustaw(admin_client, praca, e_issn, akcja="usun")

    praca.refresh_from_db()
    assert praca.e_issn == ""
    assert praca.issn == ""  # ISSN (ze strzałką) nietknięty
    assert LogEntry.objects.filter(
        object_id=str(praca.pk), change_message__contains="e-ISSN"
    ).exists()
    (wiersz,) = RoznicaPublikacjiPBN.objects.filter(rekord_id=praca.pk)
    (roznica,) = [r for r in wiersz.roznice if r.get("wiersz") == "e_issn"]
    assert roznica["ustawiono"] and roznica["usunieto"]
    assert (roznica["bpp_value_przed"], roznica["bpp_value"]) == ("8765-4321", "")
    res = admin_client.get(URL + "?fields=issn")
    assert "✓ usunięto" in res.content.decode()
    assert porownanie_widoczne(res)


def porownanie_widoczne(res):
    """Usunięcie przyciskiem nie zakrywa pracy jako „zmienionej po
    przeliczeniu” — to zmiana zrobiona z tej listy."""
    return all(not p["nieaktualne"] for p in res.context["comparisons"])


@pytest.mark.django_db
def test_usun_w_bpp_nie_usuwa_poprawionej_wartosci(admin_client, uczelnia):
    """Strażnik: wartość w BPP zmieniona po wyświetleniu listy — „usuń
    w BPP” niczego nie usuwa (token z listy nie pasuje)."""
    praca = _praca(
        uczelnia,
        [{"current": True, "object": {"title": "Ta sama", "year": 2023}}],
        tytul_oryginalny="Ta sama",
        e_issn="8765-4321",
    )
    core.przelicz()
    e_issn = _roznica(admin_client.get(URL + "?fields=issn"), "e-ISSN")
    Wydawnictwo_Ciagle.objects.filter(pk=praca.pk).update(e_issn="1111-1111")

    _ustaw(admin_client, praca, e_issn, akcja="usun")

    praca.refresh_from_db()
    assert praca.e_issn == "1111-1111"


@pytest.mark.django_db
def test_wyniki_sprzed_poprawki_bez_klucza_wiersza(admin_client, uczelnia):
    """Strażnik: wyniki przeliczenia sprzed poprawki (różnice bez klucza
    wiersza) nadal dostają strzałkę, a po zapisie — „✓ ustawiono”."""
    praca = _praca(
        uczelnia,
        [{"current": True, "object": {"title": "Tytuł w PBN", "year": 2023}}],
        tytul_oryginalny="Tytuł w BPP",
    )
    core.przelicz()
    wiersz = RoznicaPublikacjiPBN.objects.get(rekord_id=praca.pk)
    for r in wiersz.roznice:
        r.pop("wiersz", None)
    wiersz.save(update_fields=["roznice"])

    roznica = _roznica(admin_client.get(URL), "Tytuł")
    _ustaw(admin_client, praca, roznica)

    praca.refresh_from_db()
    assert praca.tytul_oryginalny == "Tytuł w PBN"
    wiersz.refresh_from_db()
    assert next(r for r in wiersz.roznice if r["key"] == "title")["ustawiono"]


def _issn_eissn(uczelnia):
    return _praca(
        uczelnia,
        [
            {
                "current": True,
                "object": {
                    "title": "Ta sama",
                    "year": 2023,
                    "journal": {"issn": "1234-5678", "eissn": "8765-4321"},
                },
            }
        ],
        tytul_oryginalny="Ta sama",
        issn="",
        e_issn="",
    )


@pytest.mark.django_db
def test_formularz_sprzed_aktualizacji_nic_nie_zmienia(admin_client, uczelnia):
    """Strona otwarta przed aktualizacją wysyła kilka wierszy pola naraz,
    bez wersji i wiersza — nic nie jest zapisywane, jest komunikat."""
    praca = _issn_eissn(uczelnia)
    core.przelicz()
    res = admin_client.get(URL + "?fields=issn")
    wybory = [
        _roznica(res, "ISSN")["strzalka"]["wybory"][0],
        _roznica(res, "e-ISSN")["strzalka"]["wybory"][0],
    ]

    res = admin_client.post(
        URL_USTAW,
        {
            "typ": "ciagle",
            "rekord": praca.pk,
            "klucz": "issn",
            "zrodlo_id": f"pbn:{praca.pbn_uid_id}:",
            "pole": wybory,
        },
        follow=True,
    )

    praca.refresh_from_db()
    assert (praca.issn, praca.e_issn) == ("", "")
    assert "Odśwież stronę" in res.content.decode()


@pytest.mark.django_db
def test_stara_karta_po_nowym_przeliczeniu_nie_oznacza(admin_client, uczelnia):
    """Kliknięcie na liście z poprzedniego przeliczenia nie oznacza
    „✓ ustawiono” różnicy z nowego przeliczenia."""
    praca = _issn_eissn(uczelnia)
    core.przelicz()
    roznica = _roznica(admin_client.get(URL + "?fields=issn"), "ISSN")
    core.przelicz()

    _ustaw(admin_client, praca, roznica)

    praca.refresh_from_db()
    assert praca.issn == "1234-5678"  # zapis tej samej wersji jest poprawny
    for wiersz in RoznicaPublikacjiPBN.objects.filter(rekord_id=praca.pk):
        assert not any(r.get("ustawiono") for r in wiersz.roznice)
