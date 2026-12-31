from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from django.utils.translation import gettext


class InputMode:
    IDENTIFIER = "identifier"
    TEXT = "text"
    #: Plik wysyłany w formularzu (PDF) — ``FetchView`` zapisuje go i jako
    #: identyfikator przekazuje dostawcy klucz zapisanego pliku.
    FILE = "file"


@dataclass
class FetchedPublication:
    """Znormalizowane dane publikacji z dowolnego dostawcy."""

    raw_data: dict
    title: str
    doi: str | None = None
    year: int | None = None
    authors: list[dict] = field(default_factory=list)
    source_title: str | None = None
    source_abbreviation: str | None = None
    issn: str | None = None
    e_issn: str | None = None
    isbn: str | None = None
    e_isbn: str | None = None
    publisher: str | None = None
    publication_type: str | None = None
    language: str | None = None
    abstract: str | None = None
    volume: str | None = None
    issue: str | None = None
    pages: str | None = None
    url: str | None = None
    license_url: str | None = None
    keywords: list[str] = field(default_factory=list)
    extra: dict = field(default_factory=dict)

    # Pola specyficzne dla patentów (biblatex ``@patent``) — wypełniane
    # best-effort, źródło jest z natury stratne (patrz handoff Track B).
    # Operator edytuje/uzupełnia je w wizardzie przed utworzeniem rekordu.
    patent_number: str | None = None
    patent_grant_number: str | None = None
    filing_date: str | None = None
    grant_date: str | None = None
    patent_type: str | None = None
    patent_holder: str | None = None
    jurisdiction: str | None = None


# Typy publikacji (znormalizowane do słownika CrossRef), dla których redaktorzy
# podani przez dostawcę są redaktorami TEJ pracy. Dla rozdziałów i referatów
# (``book-chapter``, ``proceedings-article`` itd.) pole ``editor`` opisuje
# redaktorów książki/tomu nadrzędnego — tych NIE dopisujemy do rozdziału.
TYPY_Z_WLASNYMI_REDAKTORAMI = frozenset(
    {
        "book",
        "edited-book",
        "monograph",
        "reference-book",
        "book-set",
        "proceedings",
    }
)


def dolacz_redaktorow(
    authors: list[dict], editors: list[dict], publication_type: str | None
) -> list[dict]:
    """Zwróć listę osób do kroku „Autorzy": najpierw redaktorzy, potem autorzy.

    Redaktorzy dostają klucz ``typ_ogolny`` = ``TO_REDAKTOR`` (z ``bpp.const``),
    który dopasowanie autorów przenosi na ``ImportedAuthor.typ_ogolny``, a
    tworzenie rekordu — na typ odpowiedzialności „red.". Kolejność
    (redaktorzy, potem autorzy) jest taka sama jak przy imporcie z PBN
    (``pbn_integrator``) i w istniejących rekordach monografii redagowanych.

    Dla typów spoza ``TYPY_Z_WLASNYMI_REDAKTORAMI`` redaktorzy są pomijani.
    """
    from bpp.const import TO_REDAKTOR

    if not editors or publication_type not in TYPY_Z_WLASNYMI_REDAKTORAMI:
        return list(authors)
    return [{**e, "typ_ogolny": TO_REDAKTOR} for e in editors] + list(authors)


@dataclass
class SplitRecord:
    """Pojedynczy rekord wyodrębniony z surowego wejścia providera.

    ``ok is False`` oznacza fragment, który się nie sparsował (np. uszkodzony
    blok BibTeX) — niesiemy go dalej, żeby nic nie znikało po cichu.
    """

    raw: str
    ok: bool = True
    title: str = ""
    error: str = ""


class DataProvider(ABC):
    """Bazowa klasa abstrakcyjna dla dostawców danych."""

    # Uczelnia kontekstu (multi-hosted) — ustawiana przez ``get_provider``.
    # Dostawcy zależni od konfiguracji PBN (``PbnProvider``) czytają z niej
    # credentiale; dostawcy niezależni (CrossRef, DSpace) ignorują.
    uczelnia = None
    #: Pełny komunikat dla redaktora, gdy ``fetch`` zwrócił ``None``, bo
    #: dostawca nie zna identyfikatora (zwykle literówka) — zamiast ogólnego
    #: „Problem dostawcy”, który sugeruje awarię serwera.
    komunikat_braku = None
    #: ``True``, gdy ``fetch`` zwrócił ``None``, bo źródło odpowiedziało, ale
    #: nie ma pracy o takim identyfikatorze. To nie awaria importu — sesja
    #: dostaje rodzaj błędu „źródło nie zna identyfikatora”.
    nieznany_identyfikator = False

    @property
    @abstractmethod
    def name(self) -> str:
        """Nazwa dostawcy, np. 'CrossRef'."""

    @property
    @abstractmethod
    def identifier_label(self) -> str:
        """Etykieta pola identyfikatora, np. 'DOI'."""

    @property
    def choice_label(self) -> str:
        """Etykieta opcji na liście wyboru źródła danych.

        Domyślnie identyczna z ``name``, ale provider może ją nadpisać,
        żeby od razu podpowiedzieć operatorowi, czego dane źródło wymaga
        (np. „CrossRef — wyszukiwanie po numerze DOI"). Wartość opcji
        (``value`` radia) pozostaje równa ``name`` — zmienia się tylko
        tekst widoczny dla użytkownika. Nazwa w języku strony (FD#745);
        nazwy bez tłumaczenia (np. „CrossRef”) zostają bez zmian."""
        return gettext(self.name)

    @property
    def input_mode(self) -> str:
        return InputMode.IDENTIFIER

    @property
    def input_placeholder(self) -> str:
        return ""

    @property
    def input_help_text(self) -> str:
        return ""

    @property
    def icon(self) -> str:
        """Klasa ikony Foundation Icons (bez kropki), np. ``fi-link``.

        Używana na kaflu wyboru źródła na stronie głównej importera.
        Domyślna ikona generycznej „strony" — providery nadpisują ją
        czymś bardziej trafnym dla swojego źródła danych."""
        return "fi-page"

    @property
    def landing_caption(self) -> str:
        """Krótki podpis „co i skąd" pod kaflem wyboru źródła.

        Domyślnie to samo co ``input_help_text``, ale ten bywa długi/
        techniczny (patrz BibTeX, WWW) — providery mogą nadpisać
        zwięźlejszą, bardziej przystępną wersją."""
        return self.input_help_text

    @classmethod
    def dostepny(cls) -> bool:
        """Czy dostawca ma być widoczny w importerze (np. skonfigurowana
        usługa zewnętrzna). Niedostępnego nie ma na kafelkach ani w
        formularzu, ale ``get_provider`` nadal go zwraca — dla sesji
        rozpoczętych, zanim usługę wyłączono."""
        return True

    def split_input(self, text: str) -> list["SplitRecord"]:
        """Rozbij surowe wejście na pojedyncze rekordy.

        Domyślnie provider jest jedno-rekordowy i zwraca wejście bez zmian.
        Providery wielo-rekordowe (BibTeX) nadpisują tę metodę.
        """
        return [SplitRecord(raw=text)]

    @abstractmethod
    def fetch(self, identifier: str) -> FetchedPublication | None:
        """Pobierz dane publikacji.
        Zwraca None jeśli nie znaleziono."""

    @abstractmethod
    def validate_identifier(self, identifier: str) -> str | None:
        """Waliduj i znormalizuj identyfikator.
        Zwraca znormalizowaną formę lub None jeśli
        niepoprawny."""

    def identifier_error(self, identifier: str) -> str | None:
        """Opcjonalny, czytelny powód odrzucenia identyfikatora (po polsku),
        pokazywany zamiast ogólnego „Nie rozpoznano formatu". ``None`` →
        komunikat ogólny."""
        return None


_providers: dict[str, type[DataProvider]] = {}


def register_provider(
    provider_cls: type[DataProvider],
):
    instance = provider_cls()
    _providers[instance.name] = provider_cls
    return provider_cls


def get_provider(name: str, uczelnia=None) -> DataProvider:
    provider = _providers[name]()
    provider.uczelnia = uczelnia
    return provider


def get_all_providers() -> list[str]:
    """Wszyscy dostawcy, także niedostępni — np. do filtrowania sesji."""
    return list(_providers.keys())


def get_available_providers() -> list[str]:
    return [name for name, cls in _providers.items() if cls.dostepny()]


def get_providers_metadata() -> dict[str, dict]:
    """Zwraca metadane providerów dla formularza."""
    result = {}
    for name, cls in _providers.items():
        if not cls.dostepny():
            continue
        instance = cls()
        result[name] = {
            "name": name,
            "choice_label": instance.choice_label,
            "identifier_label": instance.identifier_label,
            "input_mode": instance.input_mode,
            "input_placeholder": instance.input_placeholder,
            "input_help_text": instance.input_help_text,
            "icon": instance.icon,
            "landing_caption": instance.landing_caption,
        }
    return result
