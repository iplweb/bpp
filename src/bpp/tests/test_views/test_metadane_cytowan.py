"""Metadane cytowań na publicznej stronie rekordu (Google Scholar/Highwire,
Dublin Core, PRISM, EPrints, JSON-LD) — renderowane przez widok, tak jak je
widzi robot Google Scholar."""

import json
import re
from html.parser import HTMLParser

import pytest
from denorm import denorms
from model_bakery import baker

from bpp import const
from bpp.models import (
    Autor,
    Jezyk,
    Konferencja,
    Wydawca,
    Zrodlo,
)
from bpp.models.wydawnictwo_ciagle import Wydawnictwo_Ciagle_Streszczenie


class _Meta(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta = []

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            a = dict(attrs)
            if "name" in a:
                self.meta.append((a["name"], a.get("content")))


def _strona(client, praca):
    denorms.flush()
    praca.refresh_from_db()
    res = client.get(praca.get_absolute_url(), follow=True)
    assert res.status_code == 200
    html = res.content.decode("utf-8")
    head = html.split("<body", 1)[0]
    p = _Meta()
    p.feed(head)
    ld = re.search(
        r'<script type="application/ld\+json">(.*?)</script>', head, re.S
    ).group(1)
    return head, p.meta, json.loads(ld)


def _wartosci(meta, nazwa):
    return [c for n, c in meta if n == nazwa]


def _typ(typ_ogolny, skrot):
    from bpp.models import Typ_Odpowiedzialnosci

    return Typ_Odpowiedzialnosci.objects.get_or_create(
        skrot=skrot, defaults={"nazwa": skrot, "typ_ogolny": typ_ogolny}
    )[0]


@pytest.fixture
def redaktor_typ(typy_odpowiedzialnosci):
    return _typ(const.TO_REDAKTOR, "red.")


# --- 1. citation_pdf_url --------------------------------------------------


@pytest.mark.django_db
def test_pdf_url_nie_z_zewnetrznych_stron(client, wydawnictwo_ciagle):
    wydawnictwo_ciagle.www = "https://www.scopus.com/record/display.uri?eid=1"
    wydawnictwo_ciagle.public_www = "https://wydawca.example.com/artykul.pdf"
    wydawnictwo_ciagle.save()

    head, meta, ld = _strona(client, wydawnictwo_ciagle)

    assert _wartosci(meta, "citation_pdf_url") == []
    # Zewnętrzne linki zostają jako relacja i sameAs.
    assert "https://wydawca.example.com/artykul.pdf" in _wartosci(meta, "DC.relation")
    assert "https://www.scopus.com/record/display.uri?eid=1" in ld["sameAs"]


@pytest.mark.django_db
def test_pdf_url_z_tej_samej_domeny(client, wydawnictwo_ciagle):
    wydawnictwo_ciagle.public_www = "http://testserver/media/pliki/praca.pdf"
    wydawnictwo_ciagle.save()

    head, meta, ld = _strona(client, wydawnictwo_ciagle)

    assert _wartosci(meta, "citation_pdf_url") == [
        "http://testserver/media/pliki/praca.pdf"
    ]


@pytest.mark.django_db
def test_uszkodzony_adres_nie_wywraca_strony(client, wydawnictwo_ciagle):
    # Niedomknięty „[” w hoście: ``urlsplit`` rzuca ValueError. Taki adres
    # potrafi przyjść z importu (zapis bez ``full_clean``).
    type(wydawnictwo_ciagle).objects.filter(pk=wydawnictwo_ciagle.pk).update(
        public_www="https://exa[mple.com/praca.pdf"
    )

    head, meta, ld = _strona(client, wydawnictwo_ciagle)

    assert _wartosci(meta, "citation_pdf_url") == []


# --- 2. redaktorzy ----------------------------------------------------------


@pytest.mark.django_db
def test_redaktor_nie_jest_autorem(client, wydawnictwo_zwarte, jednostka, redaktor_typ):
    autor = baker.make(Autor, nazwisko="Kowalski", imiona="Jan", orcid=None)
    red = baker.make(Autor, nazwisko="Nowak", imiona="Anna", orcid=None)
    wydawnictwo_zwarte.dodaj_autora(autor, jednostka)
    wydawnictwo_zwarte.dodaj_autora(red, jednostka, typ_odpowiedzialnosci_skrot="red.")

    head, meta, ld = _strona(client, wydawnictwo_zwarte)

    assert _wartosci(meta, "citation_author") == ["Kowalski, Jan"]
    assert _wartosci(meta, "citation_editor") == ["Nowak, Anna"]
    assert _wartosci(meta, "DC.creator") == ["Jan Kowalski"]
    assert _wartosci(meta, "DC.contributor") == ["Anna Nowak"]
    assert [a["familyName"] for a in ld["author"]] == ["Kowalski"]
    assert [a["familyName"] for a in ld["editor"]] == ["Nowak"]


@pytest.mark.django_db
def test_praca_zbiorowa_tylko_redaktorzy(
    client, wydawnictwo_zwarte, jednostka, redaktor_typ
):
    red = baker.make(Autor, nazwisko="Nowak", imiona="Anna", orcid=None)
    wydawnictwo_zwarte.dodaj_autora(red, jednostka, typ_odpowiedzialnosci_skrot="red.")

    head, meta, ld = _strona(client, wydawnictwo_zwarte)

    # Scholar nie indeksuje rekordu bez autora — redaktorzy go zastępują.
    assert _wartosci(meta, "citation_author") == ["Nowak, Anna"]
    assert _wartosci(meta, "citation_editor") == ["Nowak, Anna"]
    assert _wartosci(meta, "DC.creator") == ["Anna Nowak"]
    assert "author" not in ld
    assert [a["familyName"] for a in ld["editor"]] == ["Nowak"]


@pytest.mark.django_db
def test_orcid_autora(client, wydawnictwo_ciagle, jednostka):
    autor = baker.make(
        Autor, nazwisko="Kowalski", imiona="Jan", orcid="0000-0002-1825-0097"
    )
    wydawnictwo_ciagle.dodaj_autora(autor, jednostka)

    head, meta, ld = _strona(client, wydawnictwo_ciagle)

    assert _wartosci(meta, "citation_author_orcid") == [
        "https://orcid.org/0000-0002-1825-0097"
    ]
    assert meta.index(("citation_author", "Kowalski, Jan")) + 1 == meta.index(
        ("citation_author_orcid", "https://orcid.org/0000-0002-1825-0097")
    )


# --- 3. numer zeszytu -------------------------------------------------------


@pytest.mark.django_db
def test_numer_zeszytu(client, wydawnictwo_ciagle):
    wydawnictwo_ciagle.tom = "75"
    wydawnictwo_ciagle.nr_zeszytu = "3"
    wydawnictwo_ciagle.save()

    head, meta, ld = _strona(client, wydawnictwo_ciagle)

    assert _wartosci(meta, "citation_volume") == ["75"]
    assert _wartosci(meta, "citation_issue") == ["3"]
    assert _wartosci(meta, "prism.number") == ["3"]
    assert ld["isPartOf"]["@type"] == "PublicationIssue"
    assert ld["isPartOf"]["issueNumber"] == "3"
    assert ld["isPartOf"]["isPartOf"]["volumeNumber"] == "75"
    assert ld["isPartOf"]["isPartOf"]["isPartOf"]["@type"] == "Periodical"


# --- 4. strony --------------------------------------------------------------


@pytest.mark.django_db
def test_strony_z_polpauza(client, wydawnictwo_ciagle):
    wydawnictwo_ciagle.strony = "s. 55–60"
    wydawnictwo_ciagle.save()

    head, meta, ld = _strona(client, wydawnictwo_ciagle)

    assert _wartosci(meta, "citation_firstpage") == ["55"]
    assert _wartosci(meta, "citation_lastpage") == ["60"]
    assert _wartosci(meta, "prism.startingPage") == ["55"]
    assert _wartosci(meta, "prism.endingPage") == ["60"]
    assert ld["pageStart"] == "55"
    assert ld["pageEnd"] == "60"


@pytest.mark.django_db
def test_numer_artykulu(client, wydawnictwo_ciagle):
    wydawnictwo_ciagle.strony = "e70158: 1-13"
    wydawnictwo_ciagle.save()

    head, meta, ld = _strona(client, wydawnictwo_ciagle)

    assert _wartosci(meta, "citation_firstpage") == ["e70158"]
    assert _wartosci(meta, "citation_lastpage") == []
    assert "pageEnd" not in ld


@pytest.mark.django_db
def test_ksiazka_bez_zakresu_stron(client, wydawnictwo_zwarte):
    wydawnictwo_zwarte.strony = "270"
    wydawnictwo_zwarte.save()

    head, meta, ld = _strona(client, wydawnictwo_zwarte)

    assert _wartosci(meta, "citation_firstpage") == []
    assert _wartosci(meta, "citation_lastpage") == []
    assert _wartosci(meta, "prism.startingPage") == []
    assert ld["@type"] == "Book"
    assert ld["numberOfPages"] == 270
    assert "pageStart" not in ld


# --- 5. język ---------------------------------------------------------------


@pytest.mark.django_db
def test_jezyk_kod_bcp47(client, wydawnictwo_ciagle):
    wydawnictwo_ciagle.jezyk = baker.make(
        Jezyk, nazwa="angielski testowy", skrot="ang.t", kod_bcp47="en"
    )
    wydawnictwo_ciagle.save()

    head, meta, ld = _strona(client, wydawnictwo_ciagle)

    assert _wartosci(meta, "citation_language") == ["en"]
    assert _wartosci(meta, "DC.language") == ["en"]
    assert ld["inLanguage"] == "en"


@pytest.mark.django_db
def test_jezyk_bez_kodu_nie_emitowany(client, wydawnictwo_ciagle):
    wydawnictwo_ciagle.jezyk = baker.make(
        Jezyk, nazwa="inny testowy", skrot="in.t", kod_bcp47=""
    )
    wydawnictwo_ciagle.save()

    head, meta, ld = _strona(client, wydawnictwo_ciagle)

    assert _wartosci(meta, "citation_language") == []
    assert _wartosci(meta, "DC.language") == []
    assert "inLanguage" not in ld


# --- 6. rozdziały, konferencje ----------------------------------------------


@pytest.mark.django_db
def test_rozdzial(client, zwarte_maker, wydawnictwo_zwarte):
    wydawnictwo_zwarte.tytul_oryginalny = "Książka &amp; zbiór"
    wydawnictwo_zwarte.save()
    rozdzial = zwarte_maker(
        tytul_oryginalny="Rozdział pierwszy",
        wydawnictwo_nadrzedne=wydawnictwo_zwarte,
        strony="157-166",
    )

    head, meta, ld = _strona(client, rozdzial)

    assert _wartosci(meta, "citation_inbook_title") == ["Książka & zbiór"]
    assert _wartosci(meta, "citation_book_title") == ["Książka & zbiór"]
    assert _wartosci(meta, "citation_firstpage") == ["157"]
    assert _wartosci(meta, "eprints.type") == ["book_section"]
    assert ld["@type"] == "Chapter"
    assert ld["isPartOf"]["@type"] == "Book"
    assert ld["isPartOf"]["name"] == "Książka & zbiór"
    assert ld["pageStart"] == "157"


@pytest.mark.django_db
def test_konferencja_bez_zastepczego_zrodla(client, wydawnictwo_ciagle):
    wydawnictwo_ciagle.zrodlo = baker.make(
        Zrodlo, nazwa=const.NAZWA_ZRODLA_ZASTEPCZEGO_PBN, skrot="BPBN"
    )
    wydawnictwo_ciagle.konferencja = baker.make(
        Konferencja, nazwa="AMCIS 2024 Proceedings"
    )
    wydawnictwo_ciagle.save()

    head, meta, ld = _strona(client, wydawnictwo_ciagle)

    assert _wartosci(meta, "citation_conference_title") == ["AMCIS 2024 Proceedings"]
    assert _wartosci(meta, "citation_journal_title") == []
    assert _wartosci(meta, "prism.publicationName") == []
    assert const.NAZWA_ZRODLA_ZASTEPCZEGO_PBN not in head
    assert _wartosci(meta, "eprints.type") == ["conference_item"]


# --- 7. doktoraty -----------------------------------------------------------


@pytest.mark.django_db
def test_doktorat(client, doktorat):
    head, meta, ld = _strona(client, doktorat)

    uczelnia = doktorat.jednostka.uczelnia.nazwa
    assert _wartosci(meta, "citation_dissertation_institution") == [uczelnia]
    assert _wartosci(meta, "eprints.type") == ["thesis"]
    assert ld["@type"] == "Thesis"
    assert ld["sourceOrganization"]["name"] == uczelnia


# --- 8. escapowanie, JSON-LD -------------------------------------------------


@pytest.mark.django_db
def test_tytul_bez_podwojnego_escapowania(client, wydawnictwo_ciagle):
    wydawnictwo_ciagle.tytul_oryginalny = "Fran&ccedil;ais &amp; <i>Latin</i>"
    wydawnictwo_ciagle.save()

    head, meta, ld = _strona(client, wydawnictwo_ciagle)

    assert _wartosci(meta, "citation_title") == ["Français & Latin"]
    assert _wartosci(meta, "DC.title") == ["Français & Latin"]
    assert "&amp;amp;" not in head
    assert "&amp;ccedil;" not in head
    assert ld["headline"] == "Français & Latin"


@pytest.mark.django_db
def test_json_ld_poprawny_i_kanoniczny_url(client, wydawnictwo_ciagle):
    wydawnictwo_ciagle.tom = 'tom "1" & <2>'
    wydawnictwo_ciagle.doi = '10.1/a"b&c'
    wydawnictwo_ciagle.strony = "1-2"
    wydawnictwo_ciagle.www = 'https://example.com/?a=1&b="2"'
    wydawnictwo_ciagle.save()

    head, meta, ld = _strona(client, wydawnictwo_ciagle)

    assert ld["url"] == "http://testserver" + wydawnictwo_ciagle.get_absolute_url()
    assert ld["sameAs"] == ['https://example.com/?a=1&b="2"']
    assert ld["identifier"][0]["value"] == '10.1/a"b&c'
    assert ld["isPartOf"]["volumeNumber"] == 'tom "1" & <2>'


# --- 9. drobne --------------------------------------------------------------


@pytest.mark.django_db
def test_slowa_kluczowe_bez_spacji(client, wydawnictwo_ciagle):
    wydawnictwo_ciagle.slowa_kluczowe.add(" marketing", "ekologia ")

    head, meta, ld = _strona(client, wydawnictwo_ciagle)

    assert sorted(_wartosci(meta, "citation_keywords")) == ["ekologia", "marketing"]


@pytest.mark.django_db
def test_eprints_type_artykul(client, wydawnictwo_ciagle):
    head, meta, ld = _strona(client, wydawnictwo_ciagle)
    assert _wartosci(meta, "eprints.type") == ["article"]


@pytest.mark.django_db
def test_eprints_type_ksiazka(client, wydawnictwo_zwarte):
    head, meta, ld = _strona(client, wydawnictwo_zwarte)
    assert _wartosci(meta, "eprints.type") == ["book"]


@pytest.mark.django_db
def test_streszczenie_bez_encji(client, wydawnictwo_ciagle):
    baker.make(
        Wydawnictwo_Ciagle_Streszczenie,
        rekord=wydawnictwo_ciagle,
        streszczenie="<p>Badanie &amp; analiza</p>",
    )

    head, meta, ld = _strona(client, wydawnictwo_ciagle)

    assert _wartosci(meta, "citation_abstract") == ["Badanie & analiza"]
    assert ld["description"] == "Badanie & analiza"


@pytest.mark.django_db
def test_wydawca_ksiazki(client, wydawnictwo_zwarte):
    wydawnictwo_zwarte.wydawca = baker.make(Wydawca, nazwa="Wydawnictwo Testowe")
    wydawnictwo_zwarte.save()

    head, meta, ld = _strona(client, wydawnictwo_zwarte)

    assert _wartosci(meta, "citation_publisher") == ["Wydawnictwo Testowe"]
    assert ld["publisher"]["name"] == "Wydawnictwo Testowe"


@pytest.mark.django_db
def test_patent(client, patent):
    head, meta, ld = _strona(client, patent)
    assert _wartosci(meta, "eprints.type") == ["patent"]
    assert _wartosci(meta, "citation_journal_title") == []
    assert ld["@type"] == "CreativeWork"
