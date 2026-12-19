"""Dostawca „Plik PDF” — metadane odczytane z PDF-a przez GROBID.

Widoczny tylko, gdy ustawione jest ``DJANGO_BPP_GROBID_URL``. Gdy GROBID
znajdzie w pliku DOI, importer sam dociąga brakujące dane z CrossRef i PBN
(łączenie źródeł, ``importer_publikacji.zrodla``).
"""

from django.utils.translation import gettext as _

from import_common.grobid import (
    GrobidError,
    MetadanePdf,
    grobid_dostepny,
    metadane_z_pdf,
)
from import_common.normalization import normalize_doi

from .. import pdf_storage
from . import DataProvider, FetchedPublication, InputMode, register_provider

NAZWA = pdf_storage.NAZWA_DOSTAWCY


def publikacja_z_metadanych_pdf(
    meta: MetadanePdf, nazwa_pliku=""
) -> FetchedPublication:
    return FetchedPublication(
        raw_data={
            "grobid": True,
            "plik": nazwa_pliku,
        },
        title=meta.title,
        doi=normalize_doi(meta.doi) if meta.doi else None,
        year=meta.year,
        authors=[osoba.jako_slownik() for osoba in meta.authors],
        source_title=meta.source_title,
        source_abbreviation=meta.source_abbreviation,
        issn=meta.issn,
        e_issn=meta.e_issn,
        isbn=meta.isbn,
        publisher=meta.publisher,
        # GROBID nie rozpoznaje typu pracy; nagłówek z czasopismem to
        # w praktyce artykuł. Bez czasopisma — zostawiamy redaktorowi.
        publication_type="journal-article" if meta.source_title else None,
        language=meta.language,
        abstract=meta.abstract,
        volume=meta.volume,
        issue=meta.issue,
        pages=meta.pages,
        keywords=list(meta.keywords),
    )


@register_provider
class PdfProvider(DataProvider):
    @classmethod
    def dostepny(cls) -> bool:
        return grobid_dostepny()

    @property
    def name(self) -> str:
        return NAZWA

    @property
    def choice_label(self) -> str:
        return _("Plik PDF")

    @property
    def identifier_label(self) -> str:
        return _("Plik PDF")

    @property
    def input_mode(self) -> str:
        return InputMode.FILE

    @property
    def input_help_text(self) -> str:
        return _(
            "Wybierz plik PDF z pełnym tekstem pracy albo przeciągnij go "
            "w dowolne miejsce okna. Tytuł, autorzy, DOI i źródło zostaną "
            "odczytane z pierwszej strony; gdy w pliku jest DOI, brakujące "
            "dane uzupełni CrossRef."
        )

    @property
    def icon(self) -> str:
        return "fi-page-pdf"

    @property
    def landing_caption(self) -> str:
        # O przeciąganiu pliku na okno mówi nagłówek strony startowej
        # (step_landing.html), nie kafelek.
        return _("Tytuł, autorzy i DOI odczytane z pełnego tekstu pracy.")

    def validate_identifier(self, identifier: str) -> str | None:
        return identifier if pdf_storage.poprawny_klucz(identifier) else None

    def fetch(self, identifier: str) -> FetchedPublication | None:
        sciezka = pdf_storage.sciezka_pdf(identifier)
        nazwa = pdf_storage.nazwa_z_klucza(identifier)
        if sciezka is None:
            self.komunikat_braku = (
                "Przesłanego pliku PDF nie ma już na serwerze. Prześlij go ponownie."
            )
            return None

        with open(sciezka, "rb") as f:
            dane = f.read()

        try:
            meta = metadane_z_pdf(dane, nazwa or "plik.pdf")
        except GrobidError as e:
            self.komunikat_braku = str(e)
            return None

        if meta is None or not meta.title:
            self.komunikat_braku = (
                f"Nie udało się odczytać tytułu z pliku „{nazwa}”. To może być "
                "skan bez warstwy tekstowej albo plik bez typowej strony "
                "tytułowej. Jeśli praca ma DOI, użyj importu z CrossRef."
            )
            return None

        return publikacja_z_metadanych_pdf(meta, nazwa)
