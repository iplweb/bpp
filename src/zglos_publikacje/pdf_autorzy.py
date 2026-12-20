"""Autorzy z pliku PDF — wiersze kroku „Autorzy”.

Odczyt PDF (``pdf_metadane``) zwraca listę osób z pliku (GROBID, uzupełnioną
po DOI z PBN i CrossRef). Do kroku „Autorzy” trafia CAŁA lista, w kolejności
z pliku: osoba rozpoznana w BPP jako autor uczelni — jako autor z BPP
(z jednostką i dyscypliną), każda inna — jako autor spoza BPP opisany tekstem
(imiona, nazwisko, ORCID i afiliacja z pliku).

Rozpoznawanie stosuje te same reguły, co importer publikacji
(``importer_publikacji.views.authors._dopasuj_wiersz``): najpierw
identyfikator osoby w PBN, potem ``Komparator.porownaj_author`` (ORCID,
imiona i nazwisko). Formularz zgłoszenia jest publiczny i nie ma redaktora,
który poprawi złe dopasowanie, więc reguły są ostrzejsze niż w importerze:

* bierzemy tylko dopasowanie jednoznaczne — jeden kandydat, z pewnością co
  najmniej „pierwsze imię + nazwisko” (bez dopasowania po samym inicjale),
* tylko autorów uczelni (FD#640) — autor z BPP spoza uczelni trafia do
  zgłoszenia jako wiersz tekstowy; dopasuje go redakcja (importer).

Zgłaszający widzi wpisanych autorów w kroku „Autorzy” i może każdy wiersz
zmienić albo usunąć.
"""

import re

from bpp.models import Autor
from crossref_bpp.core import Komparator, StatusPorownania

#: Najniższa pewność kandydata, którego wpisujemy sam (0.85 = wariant
#: polski/angielski imienia; 0.50 = sam inicjał — tego nie wiążemy).
MIN_PEWNOSC = 0.85

#: Ilu autorów z pliku szukamy w BPP (prace z setkami autorów — wystarczy
#: początek listy, a zapytania do bazy mają swój koszt). Dalsze osoby
#: trafiają do zgłoszenia jako autorzy spoza BPP.
MAKS_AUTOROW = 50

#: Ile osób z pliku w ogóle wpisujemy do kroku „Autorzy”.
MAKS_WIERSZY = 300

_ORCID_RE = re.compile(r"\d{4}-\d{4}-\d{4}-\d{3}[\dXx]")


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


def _autor_uczelni_z_bpp(osoba, uczelnia, juz_wpisani):
    autor = _po_pbn_uid(osoba) or _po_komparatorze(osoba)
    if autor is None or autor.pk in juz_wpisani or not _ten_sam_pbn_uid(osoba, autor):
        return None
    if autor.jest_autorem_uczelni(uczelnia):
        return autor
    return None


def _opis_osoby(osoba) -> dict | None:
    """Pola autora spoza BPP z danych osoby w pliku (``None`` bez nazwiska)."""
    nazwisko = (osoba.get("family") or "").strip()
    imiona = (osoba.get("given") or "").strip()
    if not nazwisko:
        # GROBID nie rozdzielił imion i nazwiska — cały zapis jako nazwisko.
        nazwisko, imiona = imiona, ""
    if not nazwisko:
        return None
    orcid = _ORCID_RE.search(osoba.get("orcid") or "")
    return {
        "imiona": imiona[:512],
        "nazwisko": nazwisko[:256],
        "orcid": orcid.group(0).upper() if orcid else "",
        "afiliacja": (osoba.get("affiliation") or "").strip()[:1024],
    }


def pozycje_autorow(osoby, uczelnia) -> list[dict]:
    """Cała lista autorów z pliku, w kolejności z pliku.

    ``osoby`` — słowniki w formacie dostawców importera (``family``,
    ``given``, ``orcid``, ``pbn_uid``, ``affiliation``). Zwraca listę
    pozycji: ``{"autor": pk}`` dla autora uczelni jednoznacznie
    rozpoznanego w BPP albo ``{"imiona", "nazwisko", "orcid", "afiliacja"}``
    dla każdej innej osoby (autor spoza BPP). Osoby bez nazwiska pomijamy.
    """
    wynik = []
    wpisani = set()
    for nr, osoba in enumerate((osoby or [])[:MAKS_WIERSZY]):
        autor = None
        if uczelnia is not None and nr < MAKS_AUTOROW:
            autor = _autor_uczelni_z_bpp(osoba, uczelnia, wpisani)
        if autor is not None:
            wpisani.add(autor.pk)
            wynik.append({"autor": autor.pk})
            continue
        opis = _opis_osoby(osoba)
        if opis is not None:
            wynik.append(opis)
    return wynik


def dopasuj_autorow_uczelni(osoby, uczelnia) -> list[Autor]:
    """Autorzy uczelni z BPP dla osób z pliku, w kolejności z pliku.

    Osoby bez jednoznacznego odpowiednika i autorzy spoza uczelni są
    pomijani (w zgłoszeniu trafiają tam jako autorzy spoza BPP —
    ``pozycje_autorow``).
    """
    pks = [p["autor"] for p in pozycje_autorow(osoby, uczelnia) if "autor" in p]
    autorzy = Autor.objects.in_bulk(pks)
    return [autorzy[pk] for pk in pks if pk in autorzy]


def wiersze_autorow(pozycje, rok, ukryj_dane_ukrytych_autorow=False) -> list[dict]:
    """Wartości początkowe wierszy kroku „Autorzy” dla pozycji z pliku
    (``pozycje_autorow``), w tej samej kolejności.

    Autor z BPP: jednostka — aktualna jednostka autora, jeśli formularz ją
    przyjmie; dyscyplina — tylko jedyna przypisana autorowi na rok pracy (ta
    sama reguła, co w importerze). Pozostałe pola zgłaszający wybiera sam.
    Autor spoza BPP: imiona, nazwisko, ORCID i afiliacja z pliku.

    ``ukryj_dane_ukrytych_autorow`` (zgłaszający bez uprawnień redaktorskich):
    autor ukryty w wyszukiwaniu (``pokazuj_w_wyszukiwaniu=False``) nie dostaje
    dyscypliny — podpowiedź byłaby wyciekiem jego przypisań, a walidacja
    formularza i tak ją odrzuca (dyscyplinę uzupełnia redakcja).
    """
    from importer_publikacji.views.authors import _get_dyscyplina

    from .forms import Zgloszenie_Publikacji_AutorForm

    # Dawny format w sesji (sprzed autorów spoza BPP): same pk autorów.
    pozycje = [p if isinstance(p, dict) else {"autor": p} for p in pozycje or []]

    jednostki = Zgloszenie_Publikacji_AutorForm.base_fields["jednostka"].queryset
    autorzy = Autor.objects.select_related("aktualna_jednostka").in_bulk(
        [p["autor"] for p in pozycje if p.get("autor")]
    )
    wiersze = []
    for pozycja in pozycje:
        if not pozycja.get("autor"):
            if (pozycja.get("nazwisko") or "").strip():
                wiersze.append(
                    {
                        "rok": rok,
                        "imiona": pozycja.get("imiona") or "",
                        "nazwisko": pozycja["nazwisko"],
                        "orcid": pozycja.get("orcid") or "",
                        "afiliacja": pozycja.get("afiliacja") or "",
                    }
                )
            continue
        autor = autorzy.get(pozycja["autor"])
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
        ukryty = ukryj_dane_ukrytych_autorow and not autor.pokazuj_w_wyszukiwaniu
        dyscyplina = _get_dyscyplina(autor, rok) if rok and not ukryty else None
        if dyscyplina is not None:
            wiersz["dyscyplina_naukowa"] = dyscyplina.pk
        wiersze.append(wiersz)
    return wiersze


def kandydaci_w_bpp(zpa, limit=10) -> list[tuple[Autor, str]]:
    """Podpowiedź dla redakcji: autorzy BPP pasujący do autora spoza BPP
    ze zgłoszenia ``zpa`` (te same reguły, co importer i odczyt PDF —
    ``Komparator.porownaj_author``: ORCID, imiona i nazwisko).

    Zwraca ``[(autor, opis dopasowania)]`` — niczego nie wiąże; wybór
    należy do redaktora (``admin`` → „Dopasuj autorów spoza BPP”).
    """
    wynik = Komparator.porownaj_author(
        {"family": zpa.nazwisko, "given": zpa.imiona, "orcid": zpa.orcid}
    )
    if wynik.kandydaci:
        return [
            (k.autor, f"{k.powod}, pewność {k.pewnosc:.2f}")
            for k in wynik.kandydaci[:limit]
        ]
    return [(autor, wynik.opis) for autor in (wynik.rekordy or [])[:limit]]
