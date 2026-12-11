"""Usuwanie numerów identyfikacyjnych osób z danych pobranych z POL-on.

BPP nie potrzebuje numerów PESEL ani numerów dokumentów tożsamości —
autorów dopasowujemy po identyfikatorze pracownika POL-on, ORCID, imieniu,
nazwisku i roku urodzenia. Przechowywanie tych numerów zwiększałoby tylko
skutki ewentualnego wycieku bazy (RODO: minimalizacja danych), więc
usuwamy je z JSON-a **przed** zapisem do bazy, na każdym poziomie
zagnieżdżenia.

Pola usuwane (nazwy kluczy ze specyfikacji OpenAPI modułów POL-on):

- ``pesel`` — PESEL pracownika / autora / twórcy (employees-api,
  patents-api, arts-api),
- ``peselList`` — lista numerów PESEL (employees-api, arts-api),
- ``authorPesel`` — PESEL autora osiągnięcia (arts-api),
- ``peselOrDocumentNumber`` — PESEL albo numer dokumentu (patents-api),
- ``documentNumber``, ``identificationDocumentNumber`` — numer dowodu
  osobistego, paszportu, karty pobytu itp.,
- ``documentList`` — lista dokumentów tożsamości (z numerami),
- ``number`` — **tylko** w obiekcie, który ma też ``documentType``: tak
  employees-api (``EmployeeDataResource``) podaje numer dokumentu, a przy
  ``documentType = PESEL`` — sam PESEL. W innych obiektach ``number`` to
  zwykłe pole (np. numer strony), więc zostaje.

Rodzaj dokumentu (``documentType``) i kraj wydania (``documentCountry``)
zostają — bez numeru nie identyfikują osoby.
"""

POLA_USUWANE = frozenset(
    {
        "pesel",
        "peselList",
        "authorPesel",
        "peselOrDocumentNumber",
        "documentNumber",
        "identificationDocumentNumber",
        "documentList",
    }
)

#: Pole usuwane tylko obok ``documentType`` (patrz docstring modułu).
POLE_NUMER_DOKUMENTU = "number"
POLE_RODZAJ_DOKUMENTU = "documentType"


def usun_dane_identyfikacyjne(dane):
    """Zwraca kopię ``dane`` bez numerów PESEL i dokumentów tożsamości."""
    if isinstance(dane, list):
        return [usun_dane_identyfikacyjne(x) for x in dane]
    if not isinstance(dane, dict):
        return dane
    jest_dokument = POLE_RODZAJ_DOKUMENTU in dane
    return {
        klucz: usun_dane_identyfikacyjne(wartosc)
        for klucz, wartosc in dane.items()
        if klucz not in POLA_USUWANE
        and not (jest_dokument and klucz == POLE_NUMER_DOKUMENTU)
    }
