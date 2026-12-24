"""Class-based views wizarda importera publikacji.

Każdy widok odpowiada jednemu krokowi (Index → Fetch → Verify → Source →
Authors → Review → Create → Done) plus boczne akcje na autorach i
anulowanie sesji. Moduły według kroków:

* :mod:`.lista_sesji`  — lista sesji i strona startowa,
* :mod:`.pobieranie`   — pobranie danych i start sesji importu,
* :mod:`.paczki`       — import wielu prac naraz (paczka),
* :mod:`.pbn`          — odpowiednik pracy w PBN i inne źródła,
* :mod:`.weryfikacja`  — weryfikacja, klasyfikacja, źródło, punktacja,
* :mod:`.autorzy`      — dopasowanie autorów,
* :mod:`.tworzenie`    — przegląd, utworzenie rekordu, zakończenie,
* :mod:`.wspolne`      — funkcje wspólne dla kilku kroków.

Tu jest tylko re-eksport. ``unittest.mock.patch`` musi celować w moduł,
w którym nazwa jest używana (np. ``wizard.pobieranie.get_provider``).
"""

from .autorzy import (
    AuthorCandidatesModalView,
    AuthorCreateNewView,
    AuthorDeleteView,
    AuthorInfoView,
    AuthorMatchView,
    AuthorsConfirmView,
    AuthorSetOrcidView,
    AuthorSetPbnUidView,
    AuthorsSetOrcidsView,
    AuthorsView,
    AuthorUsePbnPersonView,
    CreateUnmatchedAuthorsView,
)
from .lista_sesji import IndexView, SessionListView
from .paczki import (
    _TERMINAL_STATUSES,
    BatchEntryImportView,
    BatchEntrySkipView,
    BatchNextView,
    MultipleWorksImportDetailView,
    _importuj_wpis,
    _importuj_zablokowany_wpis,
    nastepny_wpis,
)
from .pbn import (
    PbnCheckView,
    PbnClearView,
    PbnSelectView,
    WezDaneZPbnView,
    ZrodlaView,
    _po_zmianie_odpowiednika,
)
from .pobieranie import (
    FetchView,
    _create_batch,
    _invalid_identifier_message,
    _powrot_z_pola,
    _start_import_session,
    _zgloszenie_z_pola,
)
from .tworzenie import (
    CancelView,
    CreateView,
    DoneView,
    PonowneUtworzenieView,
    ReviewView,
    _domkniete_zgloszenie,
    _przekieruj,
    _url_ponownego_utworzenia,
)
from .weryfikacja import (
    KlasyfikacjaView,
    PunktacjaView,
    SourceView,
    VerifyView,
    _date_to_iso,
)
from .wspolne import _hx_or_redirect, _patent_guard

__all__ = [
    "AuthorCandidatesModalView",
    "AuthorCreateNewView",
    "AuthorDeleteView",
    "AuthorInfoView",
    "AuthorMatchView",
    "AuthorSetOrcidView",
    "AuthorSetPbnUidView",
    "AuthorUsePbnPersonView",
    "AuthorsConfirmView",
    "AuthorsSetOrcidsView",
    "AuthorsView",
    "BatchEntryImportView",
    "BatchEntrySkipView",
    "BatchNextView",
    "CancelView",
    "CreateUnmatchedAuthorsView",
    "CreateView",
    "DoneView",
    "FetchView",
    "IndexView",
    "KlasyfikacjaView",
    "MultipleWorksImportDetailView",
    "PbnCheckView",
    "PbnClearView",
    "PbnSelectView",
    "PonowneUtworzenieView",
    "PunktacjaView",
    "ReviewView",
    "SessionListView",
    "SourceView",
    "VerifyView",
    "WezDaneZPbnView",
    "ZrodlaView",
    "_TERMINAL_STATUSES",
    "_create_batch",
    "_date_to_iso",
    "_domkniete_zgloszenie",
    "_hx_or_redirect",
    "_importuj_wpis",
    "_importuj_zablokowany_wpis",
    "_invalid_identifier_message",
    "_patent_guard",
    "_po_zmianie_odpowiednika",
    "_powrot_z_pola",
    "_przekieruj",
    "_start_import_session",
    "_url_ponownego_utworzenia",
    "_zgloszenie_z_pola",
    "nastepny_wpis",
]
