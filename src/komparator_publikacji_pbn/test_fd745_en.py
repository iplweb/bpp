"""FD#745: komparator publikacji PBN po angielsku.

Różnice zapisuje przeliczenie po polsku i po polsku je dopasowuje — strona
w wersji angielskiej tłumaczy je dopiero przy wyświetleniu, a strzałka
„← ustaw” działa tak samo jak w wersji polskiej.
"""

import pytest
from django.conf import settings
from django.utils import translation
from model_bakery import baker

from bpp.models import Jezyk, Wydawnictwo_Ciagle
from komparator_publikacji_pbn import core
from komparator_publikacji_pbn.models import RoznicaPublikacjiPBN
from komparator_publikacji_pbn.views import (
    COMPARISON_FIELDS,
    ETYKIETY_SILNIKA,
    etykieta_do_wyswietlenia,
)
from pbn_api.models import Publication

URL = "/komparator-publikacji-pbn/2022-2025/"
URL_USTAW = "/komparator-publikacji-pbn/2022-2025/ustaw-w-bpp/"

POLSKIE = [
    "Komparator publikacji PBN",
    "Porównanie danych publikacji",
    "Typ publikacji:",
    "Zastosuj filtry",
    "Przelicz porównanie",
    "Znaleziono:",
    "Wartość w BPP",
    "Numer zeszytu",
    "← ustaw",
    "Edytuj w BPP",
    "Zobacz w PBN",
    "Stan na",
]

ANGIELSKIE = [
    "PBN publication comparator",
    "Publication type:",
    "Apply filters",
    "Recalculate comparison",
    "work with differences",
    "Value in BPP",
    "Issue number",
    "← set",
    "Edit in BPP",
    "As of",
]


def _po_angielsku(client):
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"


@pytest.fixture
def jezyki():
    # Słownik bywa wyczyszczony przez wcześniejsze testy (TRUNCATE) — stąd
    # ``get_or_create`` zamiast ``get``.
    polski, _ = Jezyk.objects.get_or_create(skrot="pol.", defaults={"nazwa": "polski"})
    polski.nazwa_en = "Polish"
    polski.save()
    angielski, _ = Jezyk.objects.get_or_create(
        skrot="ang.", defaults={"nazwa": "angielski"}
    )
    angielski.nazwa_en = "English"
    angielski.pbn_uid = baker.make("pbn_api.Language", code="eng")
    angielski.save()
    return polski, angielski


@pytest.fixture
def praca(uczelnia, jezyki):
    """Praca różniąca się od PBN tytułem, numerem zeszytu i językiem."""
    polski, _angielski = jezyki
    obiekt = {
        "title": "Tytuł w PBN",
        "year": 2023,
        "issue": "7",
        "mainLanguage": "eng",
    }
    pbn = baker.make(
        Publication,
        mongoId="pbn-fd745-1",
        title="Tytuł w PBN",
        year=2023,
        status="ACTIVE",
        versions=[{"current": True, "object": obiekt}],
    )
    praca = baker.make(
        Wydawnictwo_Ciagle,
        tytul_oryginalny="Tytuł w BPP",
        rok=2023,
        nr_zeszytu="3",
        jezyk=polski,
        pbn_uid=pbn,
    )
    baker.make(
        "bpp.Wydawnictwo_Ciagle_Autor",
        rekord=praca,
        jednostka=baker.make("bpp.Jednostka", uczelnia=uczelnia),
    )
    core.przelicz()
    return praca


def _roznica(response, klucz):
    for porownanie in response.context["comparisons"]:
        for roznica in porownanie["differences"]:
            if roznica["key"] == klucz:
                return roznica
    raise AssertionError(f"brak różnicy w polu {klucz}")


def _ustaw(client, praca, klucz, strzalka):
    return client.post(
        URL_USTAW,
        {
            "typ": "ciagle",
            "rekord": praca.pk,
            "klucz": klucz,
            "zrodlo_id": strzalka["zrodlo_id"],
            "wersja": strzalka["wersja"],
            "wiersz": strzalka["wiersz"],
            "przebieg": strzalka["przebieg"],
            "pole": strzalka["wybory"],
            "filtry": "fields=title&fields=issue&fields=language",
        },
    )


@pytest.mark.django_db
def test_przeliczenie_zapisuje_roznice_po_polsku(praca):
    """Etykiety i wartości w bazie po polsku — niezależnie od języka strony."""
    wiersz = RoznicaPublikacjiPBN.objects.get(rekord_id=praca.pk)
    pola = {r["key"]: r for r in wiersz.roznice}
    assert pola["issue"]["field"] == "Numer zeszytu"
    assert pola["language"]["field"] == "Język"
    assert pola["language"]["bpp_value"] == "polski"
    assert pola["language"]["pbn_value"] == "angielski"


@pytest.mark.django_db
def test_lista_po_angielsku(admin_client, praca):
    _po_angielsku(admin_client)
    res = admin_client.get(URL + "?fields=title&fields=issue&fields=language")
    tresc = res.content.decode()

    for tekst in ANGIELSKIE:
        assert tekst in tresc, tekst
    for tekst in POLSKIE:
        assert tekst not in tresc, tekst
    # Strzałki są także w wersji angielskiej.
    assert _roznica(res, "title").get("strzalka") is not None
    assert _roznica(res, "language").get("strzalka") is not None


@pytest.mark.django_db
def test_lista_po_polsku_bez_zmian(admin_client, praca):
    res = admin_client.get(URL + "?fields=title&fields=issue")
    tresc = res.content.decode()
    for tekst in ("Komparator publikacji PBN", "Numer zeszytu", "← ustaw"):
        assert tekst in tresc, tekst
    assert "Znaleziono: <strong>1</strong> praca z różnicami" in tresc


@pytest.mark.django_db
def test_strzalka_po_angielsku_przenosi_jezyk(admin_client, praca, jezyki):
    """Język: wartość zależy od języka strony (nazwa ze słownika). Strzałka
    w EN zapisuje język z PBN, a tabela oznacza wiersz jako ustawiony —
    z polską nazwą, bo po polsku są zapisane i porównywane wyniki."""
    _, angielski = jezyki
    _po_angielsku(admin_client)
    strzalka = _roznica(admin_client.get(URL + "?fields=language"), "language")[
        "strzalka"
    ]

    res = _ustaw(admin_client, praca, "language", strzalka)

    assert res.status_code == 302
    praca.refresh_from_db()
    assert praca.jezyk == angielski
    wiersz = RoznicaPublikacjiPBN.objects.get(rekord_id=praca.pk)
    jezyk = next(r for r in wiersz.roznice if r["key"] == "language")
    assert jezyk["ustawiono"] is True
    assert jezyk["bpp_value"] == "angielski"

    res = admin_client.get(URL + "?fields=language")
    tresc = res.content.decode()
    assert "✓ set" in tresc
    assert "Record changed after recalculation" not in tresc


@pytest.mark.django_db
def test_strzalka_po_angielsku_historia_po_polsku(admin_client, praca):
    from reversion.models import Version

    _po_angielsku(admin_client)
    res = admin_client.get(URL + "?fields=title")
    _ustaw(admin_client, praca, "title", _roznica(res, "title")["strzalka"])

    praca.refresh_from_db()
    assert praca.tytul_oryginalny == "Tytuł w PBN"
    komentarz = Version.objects.get_for_object(praca).first().revision.comment
    assert "Wzbogacono z PBN" in komentarz
    assert "Tytuł oryginalny" in komentarz
    # Komunikat po zapisie — po angielsku.
    res = admin_client.get(URL + "?fields=title")
    tresc = res.content.decode()
    assert "Enriched from PBN" in tresc
    assert "The change is in the record history." in tresc


@pytest.mark.django_db
def test_streszczenie_z_jezykiem_po_angielsku(admin_client, praca, jezyki):
    """Etykieta „Streszczenie (polski)” z bazy: na stronie EN z angielską
    nazwą języka."""
    with translation.override("en"):
        nazwy = {"polski": "Polish"}
        assert (
            etykieta_do_wyswietlenia("Streszczenie (polski)", nazwy)
            == "Abstract (Polish)"
        )
        assert etykieta_do_wyswietlenia("Numer zeszytu") == "Issue number"
        assert etykieta_do_wyswietlenia("Coś nieznanego") == "Coś nieznanego"
    with translation.override("pl"):
        assert etykieta_do_wyswietlenia("Streszczenie (polski)") == (
            "Streszczenie (polski)"
        )


@pytest.mark.django_db
def test_eksport_xlsx_po_angielsku(admin_client, praca):
    from io import BytesIO

    from openpyxl import load_workbook

    _po_angielsku(admin_client)
    res = admin_client.get(URL + "?export=xlsx&fields=issue")
    arkusz = load_workbook(BytesIO(b"".join(res.streaming_content))).active
    wiersze = list(arkusz.values)
    assert wiersze[0][0] == "Type"
    assert wiersze[1][0] == "Journal article"
    assert wiersze[1][5] == "Issue number"


#: Etykiety, które po angielsku brzmią tak samo.
BEZ_TLUMACZENIA = {"DOI", "ISBN", "ISSN", "e-ISBN", "e-ISSN", "URL/WWW"}


@pytest.mark.parametrize(
    "etykieta",
    sorted(
        {
            *ETYKIETY_SILNIKA.values(),
            *(str(nazwa) for nazwa in COMPARISON_FIELDS.values()),
        }
        - BEZ_TLUMACZENIA
    ),
)
def test_etykiety_roznic_maja_tlumaczenia(etykieta):
    """Każda etykieta różnicy zapisywana przez przeliczenie ma tłumaczenie."""
    with translation.override("en"):
        assert etykieta_do_wyswietlenia(etykieta) != etykieta
