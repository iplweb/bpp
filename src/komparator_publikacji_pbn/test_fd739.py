"""FD#739: komparator publikacji PBN a streszczenie bez języka w BPP.

Strzałka „ustaw jak w PBN” przenosi wszystkie streszczenia pracy naraz,
a lista bywa policzona wcześniej — nie zastępuje więc streszczeń (to robi
redaktor na ekranie „Wzbogać z PBN”), tylko o tym informuje."""

import pytest
from model_bakery import baker

from bpp.models import Jezyk, Wydawnictwo_Ciagle
from komparator_publikacji_pbn import core
from pbn_api.models import Publication

URL = "/komparator-publikacji-pbn/2022-2025/?fields=abstract"
URL_USTAW = "/komparator-publikacji-pbn/2022-2025/ustaw-w-bpp/"

TEKST_EN = (
    "Adults treated for hematological malignancies may experience clinically "
    "significant posttraumatic stress symptoms during intensive treatment. "
    "We conducted a systematic review and meta-analysis to estimate the "
    "prevalence of these symptoms in adult patients."
)


POLSKIE = (
    "Dorośli leczeni z powodu nowotworów hematologicznych mogą doświadczać "
    "klinicznie istotnych objawów stresu pourazowego podczas leczenia."
)


def _jezyk(skrot, kod):
    from pbn_api.models import Language

    jezyk = Jezyk.objects.get(skrot=skrot)
    jezyk.pbn_uid = Language.objects.filter(code=kod).first() or baker.make(
        Language, code=kod
    )
    jezyk.save()
    return jezyk


def _praca(uczelnia, abstracts):
    obiekt = {"title": "Ta sama", "year": 2023, "abstracts": abstracts}
    pbn = baker.make(
        Publication,
        mongoId="pbn-fd739",
        title="Ta sama",
        year=2023,
        status="ACTIVE",
        versions=[{"current": True, "object": obiekt}],
    )
    praca = baker.make(
        Wydawnictwo_Ciagle, tytul_oryginalny="Ta sama", rok=2023, pbn_uid=pbn
    )
    baker.make(
        "bpp.Wydawnictwo_Ciagle_Autor",
        rekord=praca,
        jednostka=baker.make("bpp.Jednostka", uczelnia=uczelnia),
    )
    return praca


def _roznice(res):
    return [
        r
        for p in res.context["comparisons"]
        for r in p["differences"]
        if r["key"] == "abstract"
    ]


@pytest.mark.django_db
def test_strzalka_nie_zastepuje_streszczenia_bez_jezyka(admin_client, uczelnia, jezyki):
    _jezyk("ang.", "eng")
    praca = _praca(uczelnia, {"eng": TEKST_EN})
    stare = TEKST_EN.replace("adult patients", "older adult patients")
    praca.streszczenia.create(streszczenie=stare)
    core.przelicz()

    roznice = _roznice(admin_client.get(URL))

    assert roznice
    assert all("strzalka" not in r for r in roznice)
    assert "Wzbogać z PBN" in roznice[0]["bez_strzalki"]
    assert praca.streszczenia.get().streszczenie == stare


@pytest.mark.django_db
def test_strzalka_przy_mieszance_tylko_dodaje(admin_client, uczelnia, jezyki):
    """Angielskie do zastąpienia (bez języka), polskiego brak: strzałka
    dodaje polskie, angielskiego nie rusza."""
    _jezyk("ang.", "eng")
    polski = _jezyk("pol.", "pol")
    praca = _praca(uczelnia, {"eng": TEKST_EN, "pol": POLSKIE})
    stare = TEKST_EN.replace("adult patients", "older adult patients")
    praca.streszczenia.create(streszczenie=stare)
    core.przelicz()

    strzalka = next(
        r["strzalka"] for r in _roznice(admin_client.get(URL)) if "strzalka" in r
    )
    admin_client.post(
        URL_USTAW,
        {
            "typ": "ciagle",
            "rekord": praca.pk,
            "klucz": "abstract",
            "wiersz": strzalka["wiersz"],
            "wersja": strzalka["wersja"],
            "przebieg": strzalka["przebieg"],
            "zrodlo_id": strzalka["zrodlo_id"],
            "pole": strzalka["wybory"],
            "filtry": "",
        },
    )

    assert sorted(
        praca.streszczenia.values_list("streszczenie", "jezyk_streszczenia")
    ) == sorted([(stare, None), (POLSKIE, polski.pk)])
