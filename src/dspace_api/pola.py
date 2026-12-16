"""Pola źródłowe BPP eksportowane do DSpace i ich mapowanie na metadane.

Adaptery (``dspace_api.adapters``) zwracają słownik „źródło → lista
wartości”, gdzie źródło to klucz z :data:`ZRODLA`. Na nazwy pól metadanych
DSpace (``schema.element[.qualifier]``) tłumaczy je dopiero
:func:`zbuduj_metadane` według mapowania z :func:`mapowanie_pol_dla`:
domyślnego z kodu (:data:`DOMYSLNE_POLA`), nadpisanego wierszami
``Mapowanie_Pola_DSpace`` danej uczelni.
"""

import re
from typing import NamedTuple

from django.core.validators import RegexValidator

#: Zamknięta lista pól źródłowych BPP: (klucz, opis, domyślne pole DSpace).
#: Domyślne ``None`` = pole nie jest wysyłane, dopóki administrator nie
#: wskaże dla niego pola DSpace w ustawieniach uczelni.
#: Kolejność wyznacza też kolejność wartości, gdy kilka źródeł trafia do
#: tego samego pola DSpace.
_ZRODLA = (
    ("tytul", "Tytuł oryginalny", "dc.title"),
    ("rok", "Rok", "dc.date.issued"),
    ("streszczenie", "Streszczenie (pierwsze niepuste)", "dc.description.abstract"),
    ("doi", "DOI", "dc.identifier.doi"),
    (
        "dane_badawcze",
        "Surowe dane badawcze (adres; sam DOI jako https://doi.org/…)",
        "dc.relation.uri",
    ),
    (
        "adres_bpp",
        "Adres pracy w BPP (strona rekordu)",
        "dc.identifier.bpp",
    ),
    (
        "jezyk",
        "Język (skrót; gdy brak — domyślny język uczelni)",
        "dc.language.iso",
    ),
    ("typ", "Typ dokumentu (article, book, patent, …)", "dc.type"),
    ("slowa_kluczowe", "Słowa kluczowe (polskie i angielskie)", "dc.subject"),
    (
        "dyscypliny",
        "Dyscypliny (dziedzina::dyscyplina wg klasyfikacji 2022)",
        "dc.subject",
    ),
    (
        "autorzy",
        "Autorzy (w kolejności, bez redaktorów; w pracach dyplomowych — autor pracy)",
        "dc.contributor.author",
    ),
    (
        "redaktorzy",
        "Redaktorzy (także redaktorzy tłumaczenia), w kolejności",
        "dc.contributor.editor",
    ),
    ("promotor", "Promotor (praca doktorska)", "dc.contributor.advisor"),
    ("issn", "ISSN (wydawnictwo ciągłe)", "dc.identifier.issn"),
    ("zrodlo", "Źródło — tytuł czasopisma", "dc.relation.ispartof"),
    ("isbn", "ISBN (wydawnictwo zwarte)", "dc.identifier.isbn"),
    ("wydawca", "Wydawca (wydawnictwo zwarte)", "dc.publisher"),
    (
        "patent_numer",
        "Numer patentu (prawa wyłącznego; gdy brak — numer zgłoszenia)",
        "dc.identifier",
    ),
    (
        "patent_numer_zgloszenia",
        "Numer zgłoszenia patentu (gdy jest już numer prawa wyłącznego)",
        "dc.identifier.other",
    ),
    ("patent_data_zgloszenia", "Data zgłoszenia patentu", "dc.date.submitted"),
    # Pola dodatkowe — domyślnie niewysyłane.
    ("e_issn", "e-ISSN", None),
    ("e_isbn", "e-ISBN", None),
    ("www", "Adres WWW (płatny dostęp)", None),
    ("public_www", "Adres WWW (wolny dostęp)", None),
    ("pubmed_id", "PubMed ID", None),
    ("pmc_id", "PubMed Central ID", None),
    ("tom", "Tom", None),
    ("nr_zeszytu", "Numer zeszytu", None),
    ("strony", "Strony", None),
)

#: Źródła, których domyślne pole wysyłamy tylko wtedy, gdy jest w zapisanym
#: rejestrze pól DSpace uczelni. ``dc.identifier.bpp`` mają nasze instalacje
#: DSpace (dspace-iplweb), ale standardowy DSpace go nie ma — a nieznane pole
#: sprawia, że DSpace odrzuca cały item. Jawne mapowanie administratora
#: działa jak dla innych pól (sprawdza je formularz mapowania).
DOMYSLNE_TYLKO_Z_REJESTRU = frozenset({"adres_bpp"})


def _opis_domyslnego(klucz, pole):
    if not pole:
        return "nie wysyłane"
    if klucz in DOMYSLNE_TYLKO_Z_REJESTRU:
        return f"{pole}, gdy jest w rejestrze pól DSpace"
    return pole


ZRODLA = tuple(
    (klucz, f"{opis} — domyślnie {_opis_domyslnego(klucz, pole)}")
    for klucz, opis, pole in _ZRODLA
)
KOLEJNOSC_ZRODEL = tuple(klucz for klucz, _, _ in _ZRODLA)
DOMYSLNE_POLA = {klucz: pole for klucz, _, pole in _ZRODLA}

#: ``schema.element[.qualifier]`` — prefiks schematu DSpace nie może mieć
#: kropek, przecinków ani spacji i ma najwyżej 32 znaki; element i kwalifikator
#: też bez kropek i spacji.
WZOR_POLA_DSPACE = re.compile(
    r"^[A-Za-z0-9_-]{1,32}\.[A-Za-z0-9_-]{1,64}(\.[A-Za-z0-9_-]{1,64})?$"
)

walidator_pola_dspace = RegexValidator(
    WZOR_POLA_DSPACE,
    "Podaj pole DSpace w postaci schemat.element albo "
    "schemat.element.kwalifikator, np. dc.identifier.uri.",
)


def mapowanie_pol_dla(uczelnia):
    """Słownik „źródło → pole DSpace albo ``None``” dla uczelni.

    Wiersz ``Mapowanie_Pola_DSpace`` nadpisuje domyślne mapowanie z kodu;
    wiersz wyłączony (``wlaczone=False``) oznacza „nie wysyłaj”. Źródła bez
    wiersza dostają mapowanie domyślne, więc instalacja bez konfiguracji
    wysyła dokładnie to, co dotąd.

    Źródła z :data:`DOMYSLNE_TYLKO_Z_REJESTRU` bez wiersza mapowania
    dostają domyślne pole tylko wtedy, gdy jest ono w zapisanym rejestrze
    pól DSpace uczelni; gdy rejestru brak albo pola w nim nie ma — nie są
    wysyłane (bez pytania DSpace o rejestr)."""
    from dspace_api.models import Mapowanie_Pola_DSpace

    mapowanie = dict(DOMYSLNE_POLA)
    if uczelnia is None:
        for zrodlo in DOMYSLNE_TYLKO_Z_REJESTRU:
            mapowanie[zrodlo] = None
        return mapowanie
    jawne = set()
    for zrodlo, pole, wlaczone in Mapowanie_Pola_DSpace.objects.filter(
        uczelnia=uczelnia
    ).values_list("zrodlo", "pole_dspace", "wlaczone"):
        if zrodlo in mapowanie:
            mapowanie[zrodlo] = pole if wlaczone and pole else None
            jawne.add(zrodlo)
    domyslne_z_rejestru = DOMYSLNE_TYLKO_Z_REJESTRU - jawne
    if domyslne_z_rejestru:
        from dspace_api.rejestr import zapisany_rejestr

        rejestr = zapisany_rejestr(uczelnia)
        pola_rejestru = set(rejestr.pola) if rejestr is not None else set()
        for zrodlo in domyslne_z_rejestru:
            if mapowanie[zrodlo] not in pola_rejestru:
                mapowanie[zrodlo] = None
    return mapowanie


#: ``confidence`` DSpace dla wartości z authority: CF_ACCEPTED.
CONFIDENCE_ZAAKCEPTOWANE = 600


class WartoscZAuthority(NamedTuple):
    """Wartość pola z identyfikatorem ``authority`` (np. autor z BPP)."""

    value: str
    authority: str


def _znak_sterujacy(znak):
    """Odpowiednik ``Character.isISOControl`` z Javy: U+0000–U+001F
    i U+007F–U+009F."""
    kod = ord(znak)
    return kod <= 0x1F or 0x7F <= kod <= 0x9F


def jak_zapisze_dspace(wartosc):
    """Tekst w postaci, w jakiej DSpace zapisze go w metadanych.

    DSpace (``DSpaceObjectServiceImpl.addMetadata``) przy zapisie każdej
    wartości robi ``value.trim()`` (Java: usuwa z obu końców znaki
    <= U+0020), a potem zamienia na spację każdy znak, dla którego
    ``Character.isISOControl`` jest prawdą, poza ``\\t``, ``\\n``
    i ``\\r``. Bez tego tekst wklejony z PDF-a (np. ``\\x0c``) w DSpace
    różni się od wysłanego przez BPP i każda kolejna aktualizacja widzi
    fałszywy konflikt. Wartości inne niż tekst — bez zmian."""
    if not isinstance(wartosc, str):
        return wartosc
    poczatek, koniec = 0, len(wartosc)
    while poczatek < koniec and wartosc[poczatek] <= " ":
        poczatek += 1
    while koniec > poczatek and wartosc[koniec - 1] <= " ":
        koniec -= 1
    return "".join(
        " " if _znak_sterujacy(z) and z not in "\t\n\r" else z
        for z in wartosc[poczatek:koniec]
    )


def _wpis(wartosc):
    if isinstance(wartosc, WartoscZAuthority):
        return {
            "value": jak_zapisze_dspace(wartosc.value),
            "language": None,
            "authority": wartosc.authority,
            "confidence": CONFIDENCE_ZAAKCEPTOWANE,
        }
    return {
        "value": jak_zapisze_dspace(wartosc),
        "language": None,
        "authority": None,
        "confidence": -1,
    }


def authority_autora(autor):
    """Identyfikator autora BPP dla pola ``authority`` w DSpace:
    ``bpp:<id>``, a gdy autor ma ORCID — ``bpp:<id>|orcid:<ORCID>``.

    ``None`` dla autora ze schowaną stroną (``pokazuj_strone_autora``) —
    jego identyfikator i strona w BPP nie są publiczne."""
    if not autor.pokazuj_strone_autora:
        return None
    wynik = f"bpp:{autor.pk}"
    if autor.orcid:
        wynik += f"|orcid:{autor.orcid.upper()}"
    return wynik


def zbuduj_metadane(wartosci, mapowanie=None):
    """Zamień słownik „źródło → wartości” na metadane DSpace.

    Tekst jest czyszczony tak, jak zrobi to DSpace przy zapisie
    (:func:`jak_zapisze_dspace`), więc ``data_sent`` zgadza się z tym, co
    będzie w repozytorium. Puste wartości są pomijane. Gdy kilka źródeł wskazuje to samo pole
    DSpace, wartości są łączone w kolejności :data:`ZRODLA`. Wartość
    :class:`WartoscZAuthority` trafia do DSpace z ``authority``
    i ``confidence`` 600, zwykły tekst — bez (``None``, -1)."""
    if mapowanie is None:
        mapowanie = DOMYSLNE_POLA
    wynik = {}
    for zrodlo in KOLEJNOSC_ZRODEL:
        pole = mapowanie.get(zrodlo)
        if not pole:
            continue
        # Pustość sprawdzana po czyszczeniu jak w DSpace: wartość z samych
        # odstępów i znaków sterujących też jest pusta.
        lista = [
            wpis
            for wpis in map(_wpis, wartosci.get(zrodlo, ()))
            if wpis["value"] not in (None, "")
        ]
        if lista:
            wynik.setdefault(pole, []).extend(lista)
    return wynik
