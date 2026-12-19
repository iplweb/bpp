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

TEKST_EN = (
    "Adults treated for hematological malignancies may experience clinically "
    "significant posttraumatic stress symptoms during intensive treatment. "
    "We conducted a systematic review and meta-analysis to estimate the "
    "prevalence of these symptoms in adult patients."
)


@pytest.mark.django_db
def test_strzalka_nie_zastepuje_streszczenia_bez_jezyka(admin_client, uczelnia, jezyki):
    angielski = Jezyk.objects.get(skrot="ang.")
    angielski.pbn_uid = baker.make("pbn_api.Language", code="eng")
    angielski.save()
    obiekt = {"title": "Ta sama", "year": 2023, "abstracts": {"eng": TEKST_EN}}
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
    stare = TEKST_EN.replace("adult patients", "older adult patients")
    praca.streszczenia.create(streszczenie=stare)
    core.przelicz()

    res = admin_client.get(URL)
    roznice = [
        r
        for p in res.context["comparisons"]
        for r in p["differences"]
        if r["key"] == "abstract"
    ]

    assert roznice
    assert all("strzalka" not in r for r in roznice)
    assert "Wzbogać z PBN" in roznice[0]["bez_strzalki"]
    assert praca.streszczenia.get().streszczenie == stare
