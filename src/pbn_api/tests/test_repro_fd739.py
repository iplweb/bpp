"""FD#739: streszczenia z CrossRef trafiały do PBN ze znacznikami JATS
(``<jats:p>`` widoczne w PBN). W BPP zostaje oryginał; znaczniki zdejmuje
dopiero wysyłka do PBN."""

import pytest
from model_bakery import baker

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


def test_puste_po_zdjeciu_jats_nie_idzie_do_pbn(pbn_wydawnictwo_zwarte_ksiazka):
    pbn_wydawnictwo_zwarte_ksiazka.streszczenia.create(
        streszczenie="<jats:title>Abstract</jats:title><jats:p> </jats:p>"
    )
    pbn_wydawnictwo_zwarte_ksiazka.streszczenia.create(streszczenie="Tekst.")

    assert _teksty(pbn_wydawnictwo_zwarte_ksiazka) == ["Tekst."]


def test_jezyk_bez_odpowiednika_w_pbn_jak_jezyk_publikacji(
    pbn_wydawnictwo_zwarte_ksiazka,
):
    """Język streszczenia (np. wykryty z treści) bez powiązania z PBN — do PBN
    idzie z językiem publikacji zamiast błędu przy wysyłce."""
    bez_pbn = baker.make("bpp.Jezyk", nazwa="Język bez PBN", pbn_uid=None)
    pbn_wydawnictwo_zwarte_ksiazka.streszczenia.create(
        streszczenie="Tekst.", jezyk_streszczenia=bez_pbn
    )

    ret = WydawnictwoPBNAdapter(pbn_wydawnictwo_zwarte_ksiazka).pbn_get_json()
    assert ret["languageData"]["abstracts"] == [
        {"lang": pbn_wydawnictwo_zwarte_ksiazka.jezyk.pbn_uid.code, "text": "Tekst."}
    ]
