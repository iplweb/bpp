"""Porównanie rekordu BPP z wersją publikacji w PBN — TYLKO do raportu.

Uzgadnianie niczego w istniejącym rekordzie nie nadpisuje; ta lista mówi
redaktorowi, gdzie dane się rozjechały.
"""

import re

from django.utils.html import strip_tags

from bpp import const
from import_common.normalization import normalize_doi, normalize_isbn

_BIALE_ZNAKI = re.compile(r"\s+")


def _tekst(wartosc):
    return _BIALE_ZNAKI.sub(" ", strip_tags(str(wartosc or ""))).strip()


def _roznica(pole, bpp, pbn):
    return {"pole": pole, "bpp": str(bpp or ""), "pbn": str(pbn or "")}


def isbn_z_pbn(obiekt):
    return obiekt.get("isbn") or (obiekt.get("book") or {}).get("isbn")


def liczba_osob(obiekt, klucz):
    """Liczba osób w ``authors`` / ``editors`` obiektu PBN (dict albo lista)."""
    return len(obiekt.get(klucz) or ())


def osoby_w_pbn(obiekt, klucz):
    """„Nazwisko Imię” osób z ``authors`` / ``editors`` obiektu PBN."""
    osoby = obiekt.get(klucz) or ()
    if isinstance(osoby, dict):
        osoby = osoby.values()
    return [
        " ".join(
            x for x in ((o or {}).get("lastName"), (o or {}).get("name")) if x
        ).strip()
        for o in osoby
    ]


def osoby_w_bpp(rekord, typ_ogolny):
    """„Nazwisko Imię” osób rekordu BPP w danej roli, w kolejności z rekordu."""
    if not hasattr(rekord, "autorzy_set"):
        autor = getattr(rekord, "autor", None)
        if typ_ogolny != const.TO_AUTOR or autor is None:
            return []
        return [f"{autor.nazwisko} {autor.imiona}".strip()]
    return [
        f"{wa.autor.nazwisko} {wa.autor.imiona}".strip()
        for wa in rekord.autorzy_set.filter(
            typ_odpowiedzialnosci__typ_ogolny=typ_ogolny
        )
        .select_related("autor")
        .order_by("kolejnosc")
    ]


def _brakujace(osoby, wzorzec):
    """Osoby z ``osoby``, których nie ma w ``wzorzec`` (z powtórzeniami)."""
    zostalo = [o.casefold() for o in wzorzec]
    brak = []
    for osoba in osoby:
        if osoba.casefold() in zostalo:
            zostalo.remove(osoba.casefold())
        else:
            brak.append(osoba)
    return brak


def _roznica_osob(etykieta, w_bpp, w_pbn):
    """Różna liczba osób: w nazwie pola, kogo brakuje po której stronie;
    w wartościach liczba i nazwiska (wyróżnione zostaną te, których brak)."""
    opis = []
    if brak := _brakujace(w_bpp, w_pbn):
        opis.append(f"brakuje w PBN: {', '.join(brak)}")
    if brak := _brakujace(w_pbn, w_bpp):
        opis.append(f"brakuje w BPP: {', '.join(brak)}")
    pole = f"{etykieta} — {'; '.join(opis)}" if opis else etykieta
    return {
        **_roznica(
            pole,
            f"{len(w_bpp)}: {', '.join(w_bpp)}" if w_bpp else "0",
            f"{len(w_pbn)}: {', '.join(w_pbn)}" if w_pbn else "0",
        ),
        # Do wyróżnienia w raporcie całych osób, nie pojedynczych słów.
        "osoby_bpp": w_bpp,
        "osoby_pbn": w_pbn,
    }


def liczba_osob_w_bpp(rekord, typ_ogolny):
    """Liczba powiązań rekordu BPP z osobami w danej roli (autor/redaktor)."""
    if not hasattr(rekord, "autorzy_set"):
        # Prace doktorskie/habilitacyjne mają jednego autora wprost w rekordzie.
        return 1 if typ_ogolny == const.TO_AUTOR else 0
    return rekord.autorzy_set.filter(
        typ_odpowiedzialnosci__typ_ogolny=typ_ogolny
    ).count()


def porownaj(rekord, obiekt):
    """Lista różnic między rekordem BPP (model źródłowy) a obiektem z PBN.

    Porównywane: tytuł, rok, DOI, ISBN (dla wydawnictw zwartych), adres WWW
    oraz liczba autorów i liczba redaktorów.
    """
    roznice = []

    tytul_bpp, tytul_pbn = _tekst(rekord.tytul_oryginalny), _tekst(obiekt.get("title"))
    if tytul_bpp.casefold() != tytul_pbn.casefold():
        roznice.append(_roznica("Tytuł", tytul_bpp, tytul_pbn))

    rok_pbn = obiekt.get("year") or (obiekt.get("book") or {}).get("year")
    if rok_pbn and str(rekord.rok) != str(rok_pbn):
        roznice.append(_roznica("Rok", rekord.rok, rok_pbn))

    doi_bpp = normalize_doi(getattr(rekord, "doi", None)) or ""
    doi_pbn = normalize_doi(obiekt.get("doi")) or ""
    if doi_bpp.lower() != doi_pbn.lower():
        roznice.append(_roznica("DOI", doi_bpp, doi_pbn))

    if hasattr(rekord, "isbn"):
        isbn_pbn = normalize_isbn(isbn_z_pbn(obiekt)) or ""
        isbny_bpp = {
            normalize_isbn(getattr(rekord, pole, None)) or ""
            for pole in ("isbn", "e_isbn")
        } - {""}
        if (isbn_pbn or isbny_bpp) and isbn_pbn not in isbny_bpp:
            roznice.append(_roznica("ISBN", ", ".join(sorted(isbny_bpp)), isbn_pbn))

    www_pbn = (obiekt.get("publicUri") or "").strip()
    www_bpp = {
        (getattr(rekord, pole, None) or "").strip() for pole in ("public_www", "www")
    } - {""}
    if (www_pbn or www_bpp) and www_pbn not in www_bpp:
        roznice.append(_roznica("Adres WWW", ", ".join(sorted(www_bpp)), www_pbn))

    for klucz, typ_ogolny, etykieta in (
        ("authors", const.TO_AUTOR, "Liczba autorów"),
        ("editors", const.TO_REDAKTOR, "Liczba redaktorów"),
    ):
        ile_bpp = liczba_osob_w_bpp(rekord, typ_ogolny)
        ile_pbn = liczba_osob(obiekt, klucz)
        if ile_bpp != ile_pbn:
            roznice.append(
                _roznica_osob(
                    etykieta,
                    osoby_w_bpp(rekord, typ_ogolny),
                    osoby_w_pbn(obiekt, klucz),
                )
            )

    return roznice
