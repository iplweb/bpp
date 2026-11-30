"""Pliki w formacie eksportu JCR, budowane w testach ze zmyślonych danych.

W repozytorium nie może być prawdziwego eksportu z JCR ani ze Scopusa: te
dane są objęte licencją, a repozytorium jest publiczne.
"""

import csv

import openpyxl
import pytest

NAGLOWEK = [
    "Journal name",
    "JCR Abbreviation",
    "Publisher",
    "ISSN",
    "eISSN",
    "Category",
    "Edition",
    "Total Citations",
    "2025 JIF",
    "JIF Quartile",
    "2025 JCI",
    "% of Citable OA",
]


def _wiersz(nazwa, issn, e_issn, kategoria, jif, kwartyl):
    return [
        nazwa,
        nazwa,
        "WYDAWCA TESTOWY",
        issn,
        e_issn,
        kategoria,
        "SCIE",
        "1,234",
        jif,
        kwartyl,
        "1.5",
        "10%",
    ]


#: Osiem wierszy, sześć czasopism (BETA ma trzy kategorie).
WIERSZE = [
    _wiersz("ALFA TESTOWA", "1111-1111", "1111-112X", "KATEGORIA A", "12.5", "Q1"),
    _wiersz("BETA TESTOWA", "2222-2222", "2222-2230", "KATEGORIA A", "4.5", "Q2"),
    _wiersz("BETA TESTOWA", "2222-2222", "2222-2230", "KATEGORIA B", "4.5", "Q1"),
    _wiersz("BETA TESTOWA", "2222-2222", "2222-2230", "KATEGORIA C", "4.5", "Q3"),
    _wiersz("Gamma Testowa", "N/A", "3333-3333", "KATEGORIA B", "3.5", "Q2"),
    _wiersz("DELTA TESTOWA", "4444-4444", "N/A", "KATEGORIA C", "2.5", "Q3"),
    _wiersz("EPSILON TESTOWA", "5555-5555", "5555-5563", "KATEGORIA A", "1.5", "Q4"),
    _wiersz("zetaTest", "6666-6666", "6666-6674", "KATEGORIA C", "N/A", "N/A"),
]
LICZBA_CZASOPISM = 6

PRZED_NAGLOWKIEM = [["Journal Data Filtered By:  Selected JCR Year: 2025"], []]
STOPKA = [
    [],
    ["Copyright (c) 2026 Clarivate"],
    ["By exporting the selected data; you agree to the Terms of Use"],
]
ARKUSZ = [*PRZED_NAGLOWKIEM, NAGLOWEK, *WIERSZE, *STOPKA]


@pytest.fixture
def jcr_xlsx_path(tmp_path):
    skoroszyt = openpyxl.Workbook()
    for wiersz in ARKUSZ:
        skoroszyt.active.append(wiersz)
    sciezka = tmp_path / "jcr.xlsx"
    skoroszyt.save(sciezka)
    return str(sciezka)


@pytest.fixture
def jcr_csv_path(tmp_path):
    sciezka = tmp_path / "jcr.csv"
    with sciezka.open("w", newline="", encoding="utf-8") as plik:
        csv.writer(plik).writerows(ARKUSZ)
    return str(sciezka)
