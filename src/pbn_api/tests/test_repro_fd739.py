"""FD#739: streszczenia z CrossRef trafiały do PBN ze znacznikami JATS
(``<jats:p>`` widoczne w PBN). W BPP zostaje oryginał; znaczniki zdejmuje
dopiero wysyłka do PBN."""

import pytest

from pbn_api.adapters.wydawnictwo import WydawnictwoPBNAdapter

pytestmark = pytest.mark.django_db


def _teksty(praca):
    ret = WydawnictwoPBNAdapter(praca).pbn_get_json()
    return [a["text"] for a in ret["languageData"]["abstracts"]]


def test_wysylka_do_pbn_bez_znacznikow_jats(pbn_wydawnictwo_zwarte_ksiazka):
    oryginal = (
        "<jats:title>Abstract</jats:title> <jats:p>Adults treated "
        "(<jats:italic>N</jats:italic> = 941) &amp; others.</jats:p>"
    )
    pbn_wydawnictwo_zwarte_ksiazka.streszczenia.create(streszczenie=oryginal)

    assert _teksty(pbn_wydawnictwo_zwarte_ksiazka) == [
        "Adults treated (N = 941) & others."
    ]
    # W bazie nadal oryginał z CrossRef.
    assert pbn_wydawnictwo_zwarte_ksiazka.streszczenia.get().streszczenie == oryginal


def test_strazniczy_inne_streszczenia_ida_bez_zmian(pbn_wydawnictwo_zwarte_ksiazka):
    """Streszczenie z PBN z zakodowanym HTML-em i zwykły tekst — bez zmian."""
    z_pbn = '<ns3:p>&lt;p style="x"&gt;Tekst&lt;/p&gt;</ns3:p>'
    zwykly = "Wynik <30 IU/dL.\n\nDrugi akapit."
    pbn_wydawnictwo_zwarte_ksiazka.streszczenia.create(streszczenie=z_pbn)
    pbn_wydawnictwo_zwarte_ksiazka.streszczenia.create(streszczenie=zwykly)

    assert sorted(_teksty(pbn_wydawnictwo_zwarte_ksiazka)) == sorted([z_pbn, zwykly])
