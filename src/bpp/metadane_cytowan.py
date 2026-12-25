"""Metadane cytowań publicznej strony rekordu.

Highwire Press (``citation_*``, czytane przez Google Scholar i menedżery
bibliografii), Dublin Core, PRISM, EPrints i Schema.org JSON-LD. Wszystkie
decyzje — kto jest autorem, czy pole „strony” to zakres czy objętość, czy
źródło jest prawdziwe — zapadają tutaj, w jednym miejscu; szablony
``browse/google_scholar.html`` i ``browse/bibliography_metadata.html`` tylko
wypisują gotowe listy par ``(nazwa, wartość)`` i słownik JSON-LD.

Wartości tekstowe są czystym tekstem (bez znaczników i bez encji HTML):
autoescape szablonu ucieka je dokładnie raz, a JSON-LD przechodzi przez
filtr ``jsonify``.
"""

import re
from urllib.parse import urlsplit

from django.urls import NoReverseMatch, reverse
from django.utils.text import Truncator

from bpp import const
from bpp.util.isbn import SEPARATORY, kanoniczny_isbn, wyglada_jak_isbn
from bpp.util.strony import liczba_stron, rozbij_strony
from bpp.util.text import rozkoduj_zakodowany_html, tekst_bez_html
from import_common.normalization import normalize_numer_zeszytu

ARTYKUL = "artykul"
ROZDZIAL = "rozdzial"
KSIAZKA = "ksiazka"
DOKTORAT = "doktorat"
HABILITACJA = "habilitacja"
PATENT = "patent"
INNE = "inne"

#: Rodzaje, w których „strony” to zakres stron w większej całości;
#: w pozostałych (książka, praca dyplomowa) to objętość.
RODZAJE_Z_ZAKRESEM_STRON = (ARTYKUL, ROZDZIAL)

_EPRINTS_TYPE = {
    ARTYKUL: "article",
    ROZDZIAL: "book_section",
    KSIAZKA: "book",
    DOKTORAT: "thesis",
    HABILITACJA: "thesis",
    PATENT: "patent",
    INNE: "other",
}

_SCHEMA_TYPE = {
    ARTYKUL: "ScholarlyArticle",
    ROZDZIAL: "Chapter",
    KSIAZKA: "Book",
    DOKTORAT: "Thesis",
    HABILITACJA: "Thesis",
    PATENT: "CreativeWork",
    INNE: "CreativeWork",
}

_SLOW_STRESZCZENIA_HIGHWIRE = 250
_SLOW_STRESZCZENIA_DC = 150

_SEP = f"[{re.escape(SEPARATORY)}]"
#: Numer nie może być wycinkiem dłuższego ciągu („978-83-…” bez jednej cyfry).
_POCZATEK_NUMERU = r"(?<![0-9])(?<![0-9][-‐‑‒–—.])"
_KONIEC_NUMERU = r"(?![0-9Xx]|[-‐‑‒–—.][0-9])"
_ISBN_W_TEKSCIE = re.compile(
    rf"{_POCZATEK_NUMERU}(?:97[89](?:{_SEP}?[0-9]){{10}}"
    rf"|[0-9](?:{_SEP}?[0-9]){{8}}{_SEP}?[0-9Xx]){_KONIEC_NUMERU}"
)
#: Etykieta „ISBN-13”/„ISBN 10”: jej cyfry nie są częścią numeru.
_ETYKIETA_ISBN = re.compile(r"ISBN(?:[-\s]?1[03])?(?=[\s:])", re.IGNORECASE)
_ISSN_W_TEKSCIE = re.compile(
    rf"{_POCZATEK_NUMERU}[0-9]{{4}}{_SEP}?[0-9]{{3}}[0-9Xx]{_KONIEC_NUMERU}"
)


def czysty_tekst(wartosc):
    """Czysty tekst jednoliniowy: bez HTML, bez encji, bez zbędnych spacji."""
    return " ".join(tekst_bez_html(wartosc).split())


def _bez_powtorzen(numery):
    """Lista numerów w zapisie z pola, bez powtórzeń różniących się
    tylko separatorami."""
    return list({kanoniczny_isbn(n): n for n in reversed(numery)}.values())[::-1]


def numery_isbn(pole):
    """Numery ISBN z ręcznie wpisanego pola.

    Pole bywa wypełnione słowem („brak”), kilkoma numerami albo numerem
    z dopiskiem („978-… (online)”). Liczy się kształt numeru; błędna suma
    kontrolna nie przeszkadza (tak wydrukowano go w książce).
    """
    if wyglada_jak_isbn(pole):
        return [pole.strip(SEPARATORY)]
    return _bez_powtorzen(
        [
            n
            for n in _ISBN_W_TEKSCIE.findall(_ETYKIETA_ISBN.sub(" ", pole))
            if wyglada_jak_isbn(n)
        ]
    )


def numery_issn(pole):
    """Numery ISSN z ręcznie wpisanego pola — jak :func:`numery_isbn`."""
    return _bez_powtorzen(_ISSN_W_TEKSCIE.findall(pole))


def _jeden_lub_lista(wartosci):
    """Wartość do JSON-LD: pojedyncza bez listy, kilka — jako lista."""
    return wartosci[0] if len(wartosci) == 1 else wartosci


def odnosnik_autora(request, autor):
    """``@id`` i ``url`` strony autora do węzła ``Person``.

    Ten sam ``@id`` ma węzeł osoby na stronie autora. Pusty słownik, gdy
    autor ma schowaną stronę — publikacja też jej wtedy nie linkuje.
    """
    if request is None or not autor.pokazuj_strone_autora or not autor.slug:
        return {}
    url = request.build_absolute_uri(autor.get_absolute_url())
    return {"@id": f"{url}#osoba", "url": url}


def rodzaj_rekordu(praca):
    model = praca._meta.model_name
    if model == "praca_doktorska":
        return DOKTORAT
    if model == "praca_habilitacyjna":
        return HABILITACJA
    if model == "patent":
        return PATENT
    if model == "wydawnictwo_ciagle":
        return ARTYKUL
    if model == "wydawnictwo_zwarte":
        charakter = getattr(praca, "charakter_formalny", None)
        if (
            praca.wydawnictwo_nadrzedne_id
            or praca.wydawnictwo_nadrzedne_w_pbn_id
            or getattr(charakter, "charakter_ogolny", None)
            == const.CHARAKTER_OGOLNY_ROZDZIAL
        ):
            return ROZDZIAL
        return KSIAZKA
    return INNE


class _Osoba:
    __slots__ = ("nazwisko", "imiona", "orcid", "odnosnik")

    def __init__(self, autor, request=None):
        self.nazwisko = (autor.nazwisko or "").strip()
        self.imiona = (autor.imiona or "").strip()
        self.orcid = (getattr(autor, "orcid", None) or "").strip()
        self.odnosnik = odnosnik_autora(request, autor)

    @property
    def nazwisko_imiona(self):
        return f"{self.nazwisko}, {self.imiona}" if self.imiona else self.nazwisko

    @property
    def imiona_nazwisko(self):
        return f"{self.imiona} {self.nazwisko}".strip()

    @property
    def orcid_url(self):
        return f"https://orcid.org/{self.orcid}" if self.orcid else None

    def jsonld(self):
        ret = {
            "@type": "Person",
            **self.odnosnik,
            "name": self.imiona_nazwisko,
            "givenName": self.imiona,
            "familyName": self.nazwisko,
        }
        if self.orcid:
            ret["identifier"] = {
                "@type": "PropertyValue",
                "propertyID": "ORCID",
                "value": self.orcid,
            }
            ret["sameAs"] = self.orcid_url
        return ret


def _podziel_osoby(autorzy, request=None):
    """``(autorzy, redaktorzy, pozostali)`` wg ogólnego typu odpowiedzialności.

    Brak typu (np. sztuczny wpis autora doktoratu bez słownika) = autor.
    """
    tworcy, redaktorzy, pozostali = [], [], []
    for wpis in autorzy or []:
        autor = getattr(wpis, "autor", None)
        if autor is None:
            continue
        typ = getattr(wpis, "typ_odpowiedzialnosci", None)
        typ_ogolny = getattr(typ, "typ_ogolny", const.TO_AUTOR)
        osoba = _Osoba(autor, request)
        if typ_ogolny == const.TO_AUTOR:
            tworcy.append(osoba)
        elif typ_ogolny == const.TO_REDAKTOR:
            redaktorzy.append(osoba)
        else:
            pozostali.append(osoba)
    return tworcy, redaktorzy, pozostali


def _url_zewnetrzne(praca):
    ret = []
    for nazwa in ("public_www", "www"):
        url = (getattr(praca, nazwa, None) or "").strip()
        if url and url not in ret:
            ret.append(url)
    return ret


def _pdf_z_tej_samej_strony(url, request):
    """``url``, jeśli to PDF serwowany z tego samego hosta co strona rekordu.

    Google Scholar przyjmuje ``citation_pdf_url`` tylko dla pliku z tej samej
    witryny co strona z metadanymi; link do serwisu wydawcy, Scopusa czy
    sklepu jest ignorowany albo psuje ocenę strony. Takie linki zostają jako
    ``DC.relation`` i JSON-LD ``sameAs``.
    """
    if request is None or not url:
        return None
    try:
        czesci = urlsplit(url)
        host_linku = (czesci.hostname or "").lower()
    except ValueError:
        # Uszkodzony adres (np. niedomknięty „[” w hoście, zły port) — bywa
        # w danych z importu; nie może wywrócić strony rekordu.
        return None
    if czesci.query or not czesci.path.lower().endswith(".pdf"):
        return None
    host = request.get_host().rsplit(":", 1)[0].lower()
    if host_linku != host:
        return None
    return url


def _adres_kanoniczny(praca, rekord, request):
    if request is None:
        return None
    slug = getattr(rekord, "slug", None) or getattr(praca, "slug", None)
    try:
        if slug:
            sciezka = reverse("bpp:browse_praca_by_slug", args=(slug,))
        else:
            sciezka = praca.get_absolute_url()
    except (NoReverseMatch, AttributeError):
        return None
    return request.build_absolute_uri(sciezka)


def _pierwsze_streszczenie(praca):
    streszczenia = getattr(praca, "streszczenia", None)
    if streszczenia is None:
        return ""
    for streszczenie in streszczenia.all():
        return czysty_tekst(rozkoduj_zakodowany_html(streszczenie.streszczenie))
    return ""


def _slowa_kluczowe(praca):
    slowa = getattr(praca, "slowa_kluczowe", None)
    if slowa is None:
        return []
    ret = []
    for tag in slowa.all():
        nazwa = czysty_tekst(tag.name)
        if nazwa and nazwa not in ret:
            ret.append(nazwa)
    return ret


def _instytucja_dyplomu(praca):
    jednostka = getattr(praca, "jednostka", None)
    if jednostka is None:
        return ""
    uczelnia = getattr(jednostka, "uczelnia", None)
    nazwa = getattr(uczelnia, "nazwa", "") or jednostka.nazwa
    return czysty_tekst(nazwa)


def _niepuste(*pary):
    """Pary ``(nazwa, wartość)`` bez pustych wartości."""
    return [(nazwa, wartosc) for nazwa, wartosc in pary if wartosc]


def _pole(praca, nazwa):
    return (getattr(praca, nazwa, "") or "").strip()


def _zrodlo(praca):
    zrodlo = getattr(praca, "zrodlo", None)
    if zrodlo is None or zrodlo.nazwa == const.NAZWA_ZRODLA_ZASTEPCZEGO_PBN:
        return ""
    return czysty_tekst(zrodlo.nazwa)


def _nazwa_obiektu(obiekt):
    return czysty_tekst(obiekt.nazwa) if obiekt is not None else ""


class MetadaneCytowan:
    """Gotowe metadane cytowań jednego rekordu.

    ``nadrzedne`` to wydawnictwo nadrzędne widoczne dla oglądającego
    (``nadrzedne_widoczne`` z widoku) — ukryta książka nie może wyciec
    przez tytuł w metadanych rozdziału.
    """

    def __init__(self, praca, autorzy, request=None, nadrzedne=None, rekord=None):
        self.praca = praca
        self.request = request
        self.rodzaj = rodzaj_rekordu(praca)
        self._ustaw_osoby(autorzy)

        self.tytul = czysty_tekst(praca.tytul_oryginalny)
        self.tytul_alternatywny = czysty_tekst(getattr(praca, "tytul", ""))
        self.rok = str(praca.rok) if praca.rok else ""
        self.jezyk = _pole(getattr(praca, "jezyk", None), "kod_bcp47")
        self.zrodlo = _zrodlo(praca)
        self.konferencja = _nazwa_obiektu(getattr(praca, "konferencja", None))
        self._ustaw_ksiazke(nadrzedne)

        self.tom = _pole(praca, "tom")
        # „0” = tryb ciągły, nie numer zeszytu (FD#742).
        self.zeszyt = normalize_numer_zeszytu(_pole(praca, "nr_zeszytu")) or ""
        self.doi = _pole(praca, "doi")
        self.issn = numery_issn(_pole(praca, "issn"))
        self.e_issn = numery_issn(_pole(praca, "e_issn"))
        self.isbn = numery_isbn(_pole(praca, "isbn")) or numery_isbn(
            _pole(self.ksiazka, "isbn")
        )
        self.wydawca = _nazwa_obiektu(getattr(praca, "wydawca", None))
        self.pubmed_id = str(getattr(praca, "pubmed_id", None) or "")
        self._ustaw_strony(getattr(praca, "strony", ""))

        self.instytucja = ""
        if self.rodzaj in (DOKTORAT, HABILITACJA):
            self.instytucja = _instytucja_dyplomu(praca)

        self.streszczenie = _pierwsze_streszczenie(praca)
        self.slowa_kluczowe = _slowa_kluczowe(praca)
        self.url_zewnetrzne = _url_zewnetrzne(praca)
        self.dane_badawcze_url = _pole(praca, "dane_badawcze_url")
        self.url = _adres_kanoniczny(praca, rekord, request)
        self.pdf_url = next(
            filter(
                None, (_pdf_z_tej_samej_strony(u, request) for u in self.url_zewnetrzne)
            ),
            None,
        )

    def _ustaw_osoby(self, autorzy):
        tworcy, self.redaktorzy, pozostali = _podziel_osoby(autorzy, self.request)
        self.autorzy = tworcy
        # Praca zbiorowa: bez autorów rekord nie trafiłby do Scholara, który
        # sam cytuje takie książki po redaktorach — redaktorzy zastępują
        # autorów (citation_author, DC.creator); w JSON-LD zostają edytorami.
        self.autorzy_cytowania = tworcy or self.redaktorzy
        self.wspoltworcy = [
            o for o in self.redaktorzy + pozostali if o not in self.autorzy_cytowania
        ]

    def _ustaw_ksiazke(self, nadrzedne):
        self.ksiazka = None
        self.tytul_ksiazki = ""
        if self.rodzaj != ROZDZIAL:
            return
        if self.praca.wydawnictwo_nadrzedne_id:
            self.ksiazka = nadrzedne
            if nadrzedne is not None:
                self.tytul_ksiazki = czysty_tekst(nadrzedne.tytul_oryginalny)
        elif self.praca.wydawnictwo_nadrzedne_w_pbn_id:
            self.tytul_ksiazki = czysty_tekst(
                self.praca.wydawnictwo_nadrzedne_w_pbn.title
            )

    def _ustaw_strony(self, strony):
        self.pierwsza_strona = self.ostatnia_strona = None
        self.liczba_stron = None
        if self.rodzaj in RODZAJE_Z_ZAKRESEM_STRON:
            self.pierwsza_strona, self.ostatnia_strona = rozbij_strony(strony)
        else:
            self.liczba_stron = liczba_stron(strony)

    def _streszczenie(self, slow):
        return Truncator(self.streszczenie).words(slow) if self.streszczenie else ""

    # --- Highwire Press / Google Scholar -----------------------------------

    def highwire(self):
        m = [("citation_title", self.tytul)]
        for osoba in self.autorzy_cytowania:
            m += _niepuste(
                ("citation_author", osoba.nazwisko_imiona),
                ("citation_author_orcid", osoba.orcid_url),
            )
        m += [("citation_editor", o.nazwisko_imiona) for o in self.redaktorzy]
        m += _niepuste(
            ("citation_publication_date", self.rok),
            ("citation_journal_title", self.zrodlo),
            ("citation_conference_title", self.konferencja),
            ("citation_inbook_title", self.tytul_ksiazki),
            ("citation_book_title", self.tytul_ksiazki),
            ("citation_dissertation_institution", self.instytucja),
            ("citation_volume", self.tom),
            ("citation_issue", self.zeszyt),
            ("citation_firstpage", self.pierwsza_strona),
            ("citation_lastpage", self.ostatnia_strona),
            ("citation_doi", self.doi),
            *(("citation_isbn", n) for n in self.isbn),
            *(("citation_issn", n) for n in self.issn),
            ("citation_publisher", self.wydawca),
            ("citation_language", self.jezyk),
            ("citation_pdf_url", self.pdf_url),
            ("citation_pmid", self.pubmed_id),
            ("citation_abstract", self._streszczenie(_SLOW_STRESZCZENIA_HIGHWIRE)),
        )
        m += [("citation_keywords", slowo) for slowo in self.slowa_kluczowe]
        return m

    # --- Dublin Core --------------------------------------------------------

    def dublin_core(self):
        m = _niepuste(
            ("DC.title", self.tytul),
            ("DC.title.alternative", self.tytul_alternatywny),
            ("DC.type", "Text"),
        )
        m += [("DC.creator", o.imiona_nazwisko) for o in self.autorzy_cytowania]
        m += [("DC.contributor", o.imiona_nazwisko) for o in self.wspoltworcy]
        m += _niepuste(
            ("DC.date", self.rok),
            ("DC.language", self.jezyk),
            ("DC.publisher", self.wydawca),
            ("DC.identifier", self.doi and f"doi:{self.doi}"),
            *(("DC.identifier", f"isbn:{n}") for n in self.isbn),
            *(("DC.identifier", f"issn:{n}") for n in self.issn),
            ("DC.description", self._streszczenie(_SLOW_STRESZCZENIA_DC)),
        )
        m += [("DC.relation", url) for url in self.url_zewnetrzne]
        m += _niepuste(("DC.relation", self.dane_badawcze_url))
        return m

    # --- PRISM --------------------------------------------------------------

    def prism(self):
        return _niepuste(
            ("prism.publicationName", self.zrodlo),
            ("prism.doi", self.doi),
            *(("prism.issn", n) for n in self.issn),
            *(("prism.eIssn", n) for n in self.e_issn),
            ("prism.volume", self.tom),
            ("prism.number", self.zeszyt),
            ("prism.startingPage", self.pierwsza_strona),
            ("prism.endingPage", self.ostatnia_strona),
            ("prism.publicationDate", self.rok),
        )

    # --- EPrints ------------------------------------------------------------

    def eprints_type(self):
        if self.rodzaj == ARTYKUL and self.konferencja and not self.zrodlo:
            return "conference_item"
        return _EPRINTS_TYPE[self.rodzaj]

    def eprints(self):
        m = [("eprints.title", self.tytul)]
        m += [
            ("eprints.creators_name", o.nazwisko_imiona) for o in self.autorzy_cytowania
        ]
        m += [("eprints.editors_name", o.nazwisko_imiona) for o in self.redaktorzy]
        m += _niepuste(("eprints.date", self.rok))
        m.append(("eprints.type", self.eprints_type()))
        return m

    # --- Schema.org JSON-LD -------------------------------------------------

    def _czasopismo_jsonld(self):
        if not self.zrodlo:
            return None
        ret = {"@type": "Periodical", "name": self.zrodlo}
        if issn := _bez_powtorzen(self.issn + self.e_issn):
            ret["issn"] = _jeden_lub_lista(issn)
        if self.tom:
            ret = {
                "@type": "PublicationVolume",
                "volumeNumber": self.tom,
                "isPartOf": ret,
            }
        if self.zeszyt:
            ret = {
                "@type": "PublicationIssue",
                "issueNumber": self.zeszyt,
                "isPartOf": ret,
            }
        return ret

    def _ksiazka_jsonld(self):
        if not self.tytul_ksiazki:
            return None
        ret = dict(
            _niepuste(
                ("@type", "Book"),
                ("name", self.tytul_ksiazki),
                ("isbn", _jeden_lub_lista(self.isbn)),
            )
        )
        if self.ksiazka is not None and self.request is not None:
            ret["url"] = self.request.build_absolute_uri(
                self.ksiazka.get_absolute_url()
            )
        return ret

    def _dyplom_jsonld(self):
        if not self.instytucja:
            return []
        return [
            (
                "sourceOrganization",
                {"@type": "CollegeOrUniversity", "name": self.instytucja},
            ),
            ("inSupportOf", "Doktorat" if self.rodzaj == DOKTORAT else "Habilitacja"),
        ]

    def jsonld(self):
        if self.rodzaj == ROZDZIAL:
            czesc_czego = self._ksiazka_jsonld()
        else:
            czesc_czego = self._czasopismo_jsonld()
        doi = self.doi and [
            {"@type": "PropertyValue", "propertyID": "DOI", "value": self.doi}
        ]
        wydawca = self.wydawca and {"@type": "Organization", "name": self.wydawca}
        # FD#707: zbiór surowych danych badawczych, na którym oparto pracę.
        dane = self.dane_badawcze_url and {
            "@type": "Dataset",
            "url": self.dane_badawcze_url,
        }
        return dict(
            _niepuste(
                ("@context", "https://schema.org"),
                ("@type", _SCHEMA_TYPE[self.rodzaj]),
                ("headline", self.tytul),
                ("name", self.tytul),
                ("alternativeHeadline", self.tytul_alternatywny),
                ("author", [o.jsonld() for o in self.autorzy]),
                ("editor", [o.jsonld() for o in self.redaktorzy]),
                ("datePublished", self.rok),
                ("inLanguage", self.jezyk),
                ("publisher", wydawca),
                ("isPartOf", czesc_czego),
                ("pageStart", self.pierwsza_strona),
                ("pageEnd", self.ostatnia_strona),
                ("numberOfPages", self.liczba_stron),
                (
                    "isbn",
                    _jeden_lub_lista(self.isbn) if self.rodzaj != ROZDZIAL else "",
                ),
                *self._dyplom_jsonld(),
                ("identifier", doi),
                ("description", self._streszczenie(_SLOW_STRESZCZENIA_DC)),
                ("keywords", self.slowa_kluczowe),
                ("isBasedOn", dane),
                ("url", self.url),
                ("sameAs", self.url_zewnetrzne),
            )
        )
