"""Autorzy uczelni rozpoznani w pliku PDF — podpowiedź do kroku „Autorzy”.

Odczyt PDF (``pdf_metadane``) zwraca listę osób z pliku (GROBID, uzupełnioną
po DOI z PBN i CrossRef). Tu szukamy ich w BPP tymi samymi regułami, co
importer publikacji (``importer_publikacji.views.authors._dopasuj_wiersz``):
najpierw identyfikator osoby w PBN, potem ``Komparator.porownaj_author``
(ORCID, imiona i nazwisko).

Formularz zgłoszenia jest publiczny i nie ma redaktora, który poprawi złe
dopasowanie, więc reguły są ostrzejsze niż w importerze:

* bierzemy tylko dopasowanie jednoznaczne — jeden kandydat, z pewnością co
  najmniej „pierwsze imię + nazwisko” (bez dopasowania po samym inicjale),
* tylko autorów uczelni (FD#640) — krok „Autorzy” służy do wskazania
  współautorów z uczelni, z jednostką i dyscypliną.

Zgłaszający widzi wpisanych autorów w kroku „Autorzy” i może ich zmienić
albo usunąć.
"""

from bpp.models import Autor
from crossref_bpp.core import Komparator, StatusPorownania

#: Najniższa pewność kandydata, którego wpisujemy sam (0.85 = wariant
#: polski/angielski imienia; 0.50 = sam inicjał — tego nie wiążemy).
MIN_PEWNOSC = 0.85

#: Ilu autorów z pliku sprawdzamy (prace z setkami autorów — wystarczy
#: początek listy, a zapytania do bazy mają swój koszt).
MAKS_AUTOROW = 50


def _po_pbn_uid(osoba):
    pbn_uid = (osoba.get("pbn_uid") or "").strip()
    if not pbn_uid:
        return None
    powiazani = list(Autor.objects.filter(pbn_uid_id=pbn_uid)[:2])
    return powiazani[0] if len(powiazani) == 1 else None


def _po_komparatorze(osoba):
    wynik = Komparator.porownaj_author(
        {
            "family": osoba.get("family") or "",
            "given": osoba.get("given") or "",
            "orcid": osoba.get("orcid") or "",
        }
    )
    if wynik.status == StatusPorownania.DOKLADNE and len(wynik.rekordy or []) == 1:
        return wynik.rekordy[0]
    if wynik.status == StatusPorownania.LUZNE:
        kandydaci = wynik.kandydaci or []
        if len(kandydaci) == 1 and kandydaci[0].pewnosc >= MIN_PEWNOSC:
            return kandydaci[0].autor
    return None


def _ten_sam_pbn_uid(osoba, autor) -> bool:
    """Inny identyfikator osoby w PBN = inna osoba (jak ``inny_pbn_uid``)."""
    pbn_uid = (osoba.get("pbn_uid") or "").strip()
    return not (pbn_uid and autor.pbn_uid_id and autor.pbn_uid_id != pbn_uid)


def dopasuj_autorow_uczelni(osoby, uczelnia) -> list[Autor]:
    """Autorzy uczelni z BPP dla osób z pliku, w kolejności z pliku.

    ``osoby`` — słowniki w formacie dostawców importera (``family``,
    ``given``, ``orcid``, ``pbn_uid``). Osoby bez jednoznacznego
    odpowiednika i autorzy spoza uczelni są pomijani.
    """
    if uczelnia is None:
        return []
    wynik = []
    for osoba in (osoby or [])[:MAKS_AUTOROW]:
        autor = _po_pbn_uid(osoba) or _po_komparatorze(osoba)
        if autor is None or autor in wynik or not _ten_sam_pbn_uid(osoba, autor):
            continue
        if autor.jest_autorem_uczelni(uczelnia):
            wynik.append(autor)
    return wynik


def wiersze_autorow(pks, rok) -> list[dict]:
    """Wartości początkowe wierszy kroku „Autorzy” dla podanych autorów.

    Jednostka — aktualna jednostka autora, jeśli formularz ją przyjmie;
    dyscyplina — tylko jedyna przypisana autorowi na rok pracy (ta sama
    reguła, co w importerze). Pozostałe pola zgłaszający wybiera sam.
    """
    from importer_publikacji.views.authors import _get_dyscyplina

    from .forms import Zgloszenie_Publikacji_AutorForm

    jednostki = Zgloszenie_Publikacji_AutorForm.base_fields["jednostka"].queryset
    autorzy = Autor.objects.select_related("aktualna_jednostka").in_bulk(pks)
    wiersze = []
    for pk in pks:
        autor = autorzy.get(pk)
        if autor is None:
            continue
        wiersz = {"rok": rok, "autor": autor.pk}
        jednostka = autor.aktualna_jednostka
        if (
            jednostka is not None
            and jednostka.przyjmuje_afiliacje()
            and jednostki.filter(pk=jednostka.pk).exists()
        ):
            wiersz["jednostka"] = jednostka.pk
        dyscyplina = _get_dyscyplina(autor, rok) if rok else None
        if dyscyplina is not None:
            wiersz["dyscyplina_naukowa"] = dyscyplina.pk
        wiersze.append(wiersz)
    return wiersze
