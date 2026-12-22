from .mixins import (  # noqa
    AdnotacjeZDatamiMixin,
    AdnotacjeZDatamiOrazPBNMixin,
    ZapiszZAdnotacjaMixin,
)

ADNOTACJE_FIELDSET = (
    "Adnotacje",
    {
        "classes": ("grp-collapse grp-closed",),
        "fields": (ZapiszZAdnotacjaMixin.readonly_fields + ("adnotacje",)),
    },
)

ADNOTACJE_Z_DATAMI_FIELDSET = (
    "Adnotacje",
    {
        "classes": ("grp-collapse grp-closed",),
        "fields": AdnotacjeZDatamiMixin.readonly_fields + ("adnotacje",),
    },
)

ADNOTACJE_Z_DATAMI_ORAZ_PBN_FIELDSET = (
    "Adnotacje",
    {
        "classes": ("grp-collapse grp-closed",),
        "fields": AdnotacjeZDatamiOrazPBNMixin.readonly_fields
        + ("adnotacje", "numer_odbitki"),
    },
)

# Prace doktorskie i habilitacyjne.
ADNOTACJE_Z_DATAMI_ORAZ_ODBITKA_FIELDSET = (
    "Adnotacje",
    {
        "classes": ("grp-collapse grp-closed",),
        "fields": AdnotacjeZDatamiMixin.readonly_fields
        + ("adnotacje", "numer_odbitki"),
    },
)

OPENACCESS_FIELDSET = (
    "OpenAccess",
    {
        "classes": ("grp-collapse grp-closed",),
        "fields": (
            "openaccess_tryb_dostepu",
            "openaccess_licencja",
            "openaccess_wersja_tekstu",
            "openaccess_czas_publikacji",
            "openaccess_ilosc_miesiecy",
            # Jedno pole formularza (FD#281) zamiast data/miesiąc/rok
            # modelu — zob. ``bpp.admin.helpers.openaccess``.
            "openaccess_data_udostepnienia",
        ),
    },
)

DWA_TYTULY = (
    "tytul_oryginalny",
    "tytul",
)

MODEL_ZE_SZCZEGOLAMI = (
    "informacje",
    "szczegoly",
    "uwagi",
    "slowa_kluczowe",
    "slowa_kluczowe_eng",
    "strony",
    "tom",
)

MODEL_Z_ISSN = (
    "issn",
    "e_issn",
)

MODEL_Z_PBN_UID = ("pbn_uid",)

MODEL_Z_OPLATA_ZA_PUBLIKACJE = (
    "opl_pub_cost_free",
    "opl_pub_research_potential",
    "opl_pub_research_or_development_projects",
    "opl_pub_other",
    "opl_pub_amount",
)

MODEL_Z_OPLATA_ZA_PUBLIKACJE_FIELDSET = (
    "Opłata za publikację",
    {"classes": ("grp-collapse grp-closed",), "fields": MODEL_Z_OPLATA_ZA_PUBLIKACJE},
)

MODEL_Z_ISBN = (
    "isbn",
    "e_isbn",
)

MODEL_Z_WWW = (
    "www",
    "dostep_dnia",
    "public_www",
    "public_dostep_dnia",
)

MODEL_Z_PUBMEDID = ("pubmed_id", "pmc_id")

MODEL_Z_DOI = ("doi",)

# FD#707: link do surowych danych badawczych (np. RepOD).
MODEL_Z_DANYMI_BADAWCZYMI = ("dane_badawcze",)

MODEL_Z_LICZBA_CYTOWAN = ("liczba_cytowan",)

MODEL_Z_ROKIEM = ("rok",)

MODEL_TYPOWANY = (
    "jezyk",
    "jezyk_alt",
    "jezyk_orig",
    "typ_kbn",
)

MODEL_PUNKTOWANY_BAZA = (
    "punkty_kbn",
    "impact_factor",
    "index_copernicus",
    "punktacja_snip",
    "punktacja_wewnetrzna",
)

MODEL_PUNKTOWANY = MODEL_PUNKTOWANY_BAZA + ("weryfikacja_punktacji",)

MODEL_PUNKTOWANY_Z_KWARTYLAMI_BAZA = MODEL_PUNKTOWANY_BAZA + (
    "kwartyl_w_scopus",
    "kwartyl_w_wos",
)

MODEL_Z_INFORMACJA_Z = ("informacja_z",)

MODEL_Z_LICZBA_ZNAKOW_WYDAWNICZYCH = ("liczba_znakow_wydawniczych",)

MODEL_ZE_STATUSEM = ("status_korekty",)

MODEL_RECENZOWANY = ("recenzowana",)

MODEL_TYPOWANY_BEZ_CHARAKTERU_FIELDSET = (
    "Typ",
    {"classes": ("",), "fields": MODEL_TYPOWANY},
)

MODEL_TYPOWANY_FIELDSET = (
    "Typ",
    {"classes": ("",), "fields": ("charakter_formalny",) + MODEL_TYPOWANY},
)

MODEL_PUNKTOWANY_FIELDSET = (
    "Punktacja",
    {"classes": ("",), "fields": MODEL_PUNKTOWANY},
)

MODEL_PUNKTOWANY_WYDAWNICTWO_CIAGLE_FIELDSET = (
    "Punktacja",
    {
        "classes": ("",),
        "fields": MODEL_PUNKTOWANY_Z_KWARTYLAMI_BAZA
        + MODEL_Z_LICZBA_CYTOWAN
        + ("weryfikacja_punktacji", "uzupelnij_punktacje"),
    },
)

# Wydawnictwa zwarte, prace doktorskie i habilitacyjne (patenty nie mają
# liczby cytowań).
MODEL_PUNKTOWANY_Z_LICZBA_CYTOWAN_FIELDSET = (
    "Punktacja",
    {
        "classes": ("",),
        "fields": MODEL_PUNKTOWANY_BAZA
        + MODEL_Z_LICZBA_CYTOWAN
        + ("weryfikacja_punktacji",),
    },
)

MODEL_OPCJONALNIE_NIE_EKSPORTOWANY_DO_API_FIELDSET = (
    "Eksport do API",
    {"classes": ("grp-collapse grp-closed",), "fields": ("nie_eksportuj_przez_api",)},
)

MODEL_Z_POLAMI_EWALUACJI_PBN = (
    "pbn_czy_projekt_fnp",
    "pbn_czy_projekt_ncn",
    "pbn_czy_projekt_nprh",
    "pbn_czy_projekt_ue",
    "pbn_czy_czasopismo_indeksowane",
    "pbn_czy_artykul_recenzyjny",
    "pbn_czy_edycja_naukowa",
)

MODEL_Z_POLAMI_EWALUACJI_PBN_FIELDSET = (
    "Pola dla PBN/SEDN",
    {
        "classes": ("grp-collapse grp-closed",),
        "fields": MODEL_Z_POLAMI_EWALUACJI_PBN,
    },
)

POZOSTALE_MODELE_FIELDSET = (
    "Pozostałe informacje",
    {
        "classes": ("",),
        "fields": MODEL_Z_INFORMACJA_Z + MODEL_ZE_STATUSEM + MODEL_RECENZOWANY,
    },
)

POZOSTALE_MODELE_WYDAWNICTWO_CIAGLE_FIELDSET = (
    "Pozostałe informacje",
    {
        "classes": ("",),
        "fields": MODEL_Z_LICZBA_ZNAKOW_WYDAWNICZYCH
        + MODEL_Z_INFORMACJA_Z
        + MODEL_ZE_STATUSEM
        + MODEL_RECENZOWANY,
    },
)

POZOSTALE_MODELE_WYDAWNICTWO_ZWARTE_FIELDSET = (
    "Pozostałe informacje",
    {
        "classes": ("",),
        "fields": MODEL_Z_LICZBA_ZNAKOW_WYDAWNICZYCH
        + MODEL_Z_INFORMACJA_Z
        + MODEL_ZE_STATUSEM
        + MODEL_RECENZOWANY,
    },
)

SERIA_WYDAWNICZA_FIELDSET = (
    "Seria wydawnicza",
    {
        "classes": ("grp-collapse grp-closed",),
        "fields": ("seria_wydawnicza", "numer_w_serii"),
    },
)

PRACA_WYBITNA_FIELDSET = (
    "Praca wybitna",
    {
        "classes": ("grp-collapse grp-closed",),
        "fields": ("praca_wybitna", "uzasadnienie_wybitnosci"),
    },
)

PRZED_PO_LISCIE_AUTOROW_FIELDSET = (
    "Dowolny tekst przed lub po liście autorów",
    {
        "classes": ("grp-collapse grp-closed",),
        "fields": ("tekst_przed_pierwszym_autorem", "tekst_po_ostatnim_autorze"),
    },
)

# Zakładka „Identyfikatory i linki”: DOI przed odpowiednikiem w PBN, bo
# przycisk „Pobierz z PBN” szuka po DOI (i po adresach WWW z sekcji niżej).
IDENTYFIKATORY_WYDAWNICTWO_FIELDSET = (
    "Identyfikatory",
    {
        "classes": ("grp-collapse",),
        "fields": MODEL_Z_DOI + MODEL_Z_PBN_UID + MODEL_Z_PUBMEDID + MODEL_Z_ISSN,
    },
)

IDENTYFIKATORY_DOKTORSKA_HABILITACYJNA_FIELDSET = (
    "Identyfikatory",
    {
        "classes": ("grp-collapse",),
        "fields": MODEL_Z_DOI + MODEL_Z_PUBMEDID,
    },
)

ADRESY_WWW_FIELDSET = (
    "Adresy WWW",
    {
        "classes": ("grp-collapse",),
        "fields": (
            "public_www",
            "public_dostep_dnia",
            "www",
            "dostep_dnia",
        )
        + MODEL_Z_DANYMI_BADAWCZYMI,
    },
)
