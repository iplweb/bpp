"""Lista autorów rekordu w API redakcji: rozwiązanie, zapis, różnice.

Pozycja listy (słownik JSON) wskazuje autora przez ``autor`` (ID) albo
``nazwisko`` + ``imiona`` (+ ``orcid``) do dopasowania; pozostałe klucze są
opcjonalne — domyślne wartości liczone są tak jak w importerze publikacji
(jednostka: aktualna autora albo obca uczelni; afiliacja: nie dla jednostki
obcej; dyscyplina: jedyna dyscyplina autora na rok pracy).

Niejednoznaczny autor NIE jest wybierany po cichu: pozycja dostaje błąd
z listą kandydatów, dopóki klient nie poda ID (albo ``utworz_autora``).
"""

from dataclasses import dataclass, field

from django.core.exceptions import ValidationError

from bpp.models import (
    Autor,
    Autor_Dyscyplina,
    Dyscyplina_Naukowa,
    Jednostka,
    Typ_Odpowiedzialnosci,
)
from bpp.wersjonowanie import zarejestruj_utworzenie
from import_common.core.autor import matchuj_autora, znajdz_kandydatow_autora

KLUCZE_POZYCJI = frozenset(
    {
        "id_autorstwa",
        "autor",
        "nazwisko",
        "imiona",
        "orcid",
        "utworz_autora",
        "jednostka",
        "dyscyplina",
        "typ_odpowiedzialnosci",
        "zapisany_jako",
        "afiliuje",
    }
)

MAKS_KANDYDATOW = 8


@dataclass
class PozycjaAutora:
    etykieta: str
    autor: Autor | None = None
    nowy_autor: dict | None = None
    jednostka: Jednostka | None = None
    dyscyplina: Dyscyplina_Naukowa | None = None
    typ_skrot: str = "aut."
    zapisany_jako: str = ""
    afiliuje: bool = True
    autorstwo: object = None
    kandydaci: list = field(default_factory=list)


def model_autorstwa(model):
    return model._meta.get_field("autorzy_set").related_model


def _opis_autora(autor):
    return {"id": autor.pk, "nazwa": str(autor)}


def _opis_kandydata(k):
    autor = k.autor
    jednostka = autor.aktualna_jednostka
    return {
        "id": autor.pk,
        "nazwa": str(autor),
        "orcid": autor.orcid or None,
        "jednostka": str(jednostka) if jednostka else None,
        "pewnosc": round(k.pewnosc, 2),
    }


def _dopasuj_autora(dane, poz, jednostka, bledy, ostrzezenia):
    nazwisko = (dane.get("nazwisko") or "").strip()
    imiona = (dane.get("imiona") or "").strip()
    orcid = (dane.get("orcid") or "").strip() or None
    if not nazwisko:
        bledy.append(f"{poz.etykieta}: podaj „autor” (ID) albo „nazwisko” i „imiona”.")
        return None
    autor = matchuj_autora(imiona, nazwisko, jednostka=jednostka, orcid=orcid)
    kandydaci = znajdz_kandydatow_autora(imiona, nazwisko, max_wyniki=MAKS_KANDYDATOW)
    poz.kandydaci = [_opis_kandydata(k) for k in kandydaci]
    if autor is not None:
        inni = [k for k in poz.kandydaci if k["id"] != autor.pk]
        if inni:
            lista = ", ".join("{} (ID {})".format(k["nazwa"], k["id"]) for k in inni)
            ostrzezenia.append(
                f"{poz.etykieta}: dopasowano „{autor}” (ID {autor.pk}), ale w bazie "
                f"są też: {lista} — sprawdź, czy to właściwa osoba."
            )
        return autor
    if dane.get("utworz_autora"):
        poz.nowy_autor = {"imiona": imiona, "nazwisko": nazwisko, "orcid": orcid}
        return None
    if poz.kandydaci:
        lista = "; ".join(
            f"{k['nazwa']} (ID {k['id']}, {k['jednostka'] or 'bez jednostki'})"
            for k in poz.kandydaci
        )
        bledy.append(
            f"{poz.etykieta} ({nazwisko} {imiona}): niejednoznaczne dopasowanie. "
            f"Kandydaci: {lista}. Podaj „autor”: ID właściwej osoby albo "
            "„utworz_autora”: true, jeśli to ktoś nowy."
        )
    else:
        bledy.append(
            f"{poz.etykieta} ({nazwisko} {imiona}): nie ma takiego autora w bazie. "
            "Podaj „autor”: ID albo „utworz_autora”: true, żeby go dodać."
        )
    return None


def _dyscyplina(wartosc):
    if isinstance(wartosc, int) or (isinstance(wartosc, str) and wartosc.isdigit()):
        return Dyscyplina_Naukowa.objects.filter(pk=int(wartosc)).first()
    return Dyscyplina_Naukowa.objects.filter(kod=str(wartosc).strip()).first()


def _domyslna_dyscyplina(autor, rok, poz, ostrzezenia):
    if autor is None or rok is None:
        return None
    przypisanie = Autor_Dyscyplina.objects.filter(autor=autor, rok=rok).first()
    if przypisanie is None:
        return None
    if przypisanie.subdyscyplina_naukowa_id:
        ostrzezenia.append(
            f"{poz.etykieta}: {autor} ma na rok {rok} dwie dyscypliny "
            f"({przypisanie.dyscyplina_naukowa}, "
            f"{przypisanie.subdyscyplina_naukowa}) — nie przypisano żadnej, "
            "wskaż „dyscyplina”."
        )
        return None
    return przypisanie.dyscyplina_naukowa


class _PominPozycje(Exception):
    """Pozycji nie da się rozwiązać. Argument (opcjonalny) to komunikat błędu
    bez etykiety pozycji; bez argumentu błąd został już dopisany."""


def _sprawdz_klucze(dane):
    if not isinstance(dane, dict):
        raise _PominPozycje("oczekiwano obiektu.")
    nieznane = set(dane) - KLUCZE_POZYCJI
    if nieznane:
        raise _PominPozycje(
            f"nieznane klucze {', '.join(sorted(nieznane))} "
            f"(dozwolone: {', '.join(sorted(KLUCZE_POZYCJI))})."
        )


def _ustal_autorstwo(dane, poz, klasa, rekord):
    if dane.get("id_autorstwa") is None:
        return
    if rekord is not None and rekord.pk:
        poz.autorstwo = klasa.objects.filter(
            rekord=rekord, pk=dane["id_autorstwa"]
        ).first()
    if poz.autorstwo is None:
        raise _PominPozycje(
            f"id_autorstwa {dane['id_autorstwa']} nie należy do tego rekordu."
        )


def _jednostka_podana(dane):
    if dane.get("jednostka") is None:
        return None
    jednostka = Jednostka.objects.filter(pk=dane["jednostka"]).first()
    if jednostka is None:
        raise _PominPozycje(f"brak jednostki o ID {dane['jednostka']}.")
    return jednostka


def _ustal_autora(dane, poz, jednostka, bledy, ostrzezenia, kandydaci):
    wiersz = poz.autorstwo
    if dane.get("autor") is not None:
        poz.autor = Autor.objects.filter(pk=dane["autor"]).first()
        if poz.autor is None:
            raise _PominPozycje(f"brak autora o ID {dane['autor']}.")
    elif wiersz is not None:
        poz.autor = wiersz.autor
    else:
        poz.autor = _dopasuj_autora(dane, poz, jednostka, bledy, ostrzezenia)
        if poz.autor is None and poz.nowy_autor is None:
            if poz.kandydaci:
                kandydaci[poz.etykieta] = poz.kandydaci
            raise _PominPozycje  # błąd dopisał już _dopasuj_autora


def _ustal_jednostke(poz, jednostka, obca):
    if jednostka is None:
        if poz.autorstwo is not None:
            jednostka = poz.autorstwo.jednostka
        elif poz.autor is not None and poz.autor.aktualna_jednostka_id:
            jednostka = poz.autor.aktualna_jednostka
        else:
            jednostka = obca
    if jednostka is None:
        raise _PominPozycje(
            "podaj „jednostka” (autor nie ma aktualnej jednostki, a uczelnia "
            "nie ma ustawionej jednostki obcej)."
        )
    poz.jednostka = jednostka


def _ustal_afiliacje(dane, poz, obca):
    if "afiliuje" in dane:
        poz.afiliuje = bool(dane["afiliuje"])
    elif poz.autorstwo is not None:
        poz.afiliuje = poz.autorstwo.afiliuje
    else:
        poz.afiliuje = not (obca is not None and poz.jednostka == obca)


def _ustal_dyscypline(dane, poz, rok, ostrzezenia):
    if "dyscyplina" in dane:
        if dane["dyscyplina"] in (None, ""):
            poz.dyscyplina = None
            return
        poz.dyscyplina = _dyscyplina(dane["dyscyplina"])
        if poz.dyscyplina is None:
            raise _PominPozycje(
                f"nieznana dyscyplina {dane['dyscyplina']!r} "
                "(podaj ID albo kod, np. „3.2”)."
            )
    elif poz.autorstwo is not None:
        poz.dyscyplina = poz.autorstwo.dyscyplina_naukowa
    elif poz.afiliuje:
        poz.dyscyplina = _domyslna_dyscyplina(poz.autor, rok, poz, ostrzezenia)


def _ustal_typ(dane, poz):
    if dane.get("typ_odpowiedzialnosci"):
        poz.typ_skrot = str(dane["typ_odpowiedzialnosci"])
    elif poz.autorstwo is not None:
        poz.typ_skrot = poz.autorstwo.typ_odpowiedzialnosci.skrot
    if not Typ_Odpowiedzialnosci.objects.filter(skrot=poz.typ_skrot).exists():
        raise _PominPozycje(
            f"nieznany typ odpowiedzialności {poz.typ_skrot!r} (np. „aut.”, „red.”)."
        )


def _ustal_zapisany_jako(dane, poz):
    if dane.get("zapisany_jako"):
        poz.zapisany_jako = str(dane["zapisany_jako"]).strip()
    elif poz.autorstwo is not None:
        poz.zapisany_jako = poz.autorstwo.zapisany_jako
    elif dane.get("nazwisko"):
        poz.zapisany_jako = (
            f"{dane['nazwisko'].strip()} {(dane.get('imiona') or '').strip()}"
        ).strip()
    else:
        poz.zapisany_jako = f"{poz.autor.nazwisko} {poz.autor.imiona}".strip()


def _rozwiaz_pozycje(
    dane, poz, *, klasa, rekord, rok, obca, bledy, ostrzezenia, kandydaci
):
    _sprawdz_klucze(dane)
    _ustal_autorstwo(dane, poz, klasa, rekord)
    jednostka = _jednostka_podana(dane)
    _ustal_autora(dane, poz, jednostka, bledy, ostrzezenia, kandydaci)
    _ustal_jednostke(poz, jednostka, obca)
    _ustal_afiliacje(dane, poz, obca)
    _ustal_dyscypline(dane, poz, rok, ostrzezenia)
    _ustal_typ(dane, poz)
    _ustal_zapisany_jako(dane, poz)


def rozwiaz_autorow(
    lista, *, model, rekord, rok, uczelnia, bledy, ostrzezenia, kandydaci=None
):
    """Lista JSON → ``PozycjaAutora``. Błędy i ostrzeżenia dopisuje do list;
    do ``kandydaci`` (słownik etykieta → lista) — kandydatów dla pozycji,
    których autora nie udało się jednoznacznie dopasować."""
    if kandydaci is None:
        kandydaci = {}
    if not isinstance(lista, list):
        bledy.append("autorzy: oczekiwano listy.")
        return []
    obca = uczelnia.obca_jednostka if uczelnia else None
    klasa = model_autorstwa(model)
    wynik = []
    for i, dane in enumerate(lista):
        poz = PozycjaAutora(etykieta=f"autor {i + 1}")
        try:
            _rozwiaz_pozycje(
                dane,
                poz,
                klasa=klasa,
                rekord=rekord,
                rok=rok,
                obca=obca,
                bledy=bledy,
                ostrzezenia=ostrzezenia,
                kandydaci=kandydaci,
            )
        except _PominPozycje as e:
            if e.args:
                bledy.append(f"{poz.etykieta}: {e.args[0]}")
            continue
        wynik.append(poz)
    return wynik


def _utworz_autora(poz, user):
    dane = poz.nowy_autor
    autor = Autor.objects.create(
        imiona=dane["imiona"], nazwisko=dane["nazwisko"], orcid=dane["orcid"]
    )
    zarejestruj_utworzenie(
        user, autor, "Utworzono przez API / MCP przy redagowaniu pracy"
    )
    return autor


def _z_etykieta(poz, e):
    return ValidationError([f"{poz.etykieta}: {m}" for m in e.messages])


def zapisz_autorow(rekord, pozycje, user):
    """Ustaw listę autorów rekordu na ``pozycje`` (w tej kolejności).

    Wiersze bez odpowiednika w ``pozycje`` są usuwane, istniejące
    aktualizowane, nowe dodawane przez ``dodaj_autora`` (te same walidacje
    co w adminie i importerze)."""
    zostaja = {p.autorstwo.pk for p in pozycje if p.autorstwo is not None}
    for wiersz in rekord.autorzy_set.all():
        if wiersz.pk not in zostaja:
            wiersz.delete()
    for kolejnosc, poz in enumerate(pozycje):
        autor = poz.autor or _utworz_autora(poz, user)
        try:
            if poz.autorstwo is None:
                rekord.dodaj_autora(
                    autor=autor,
                    jednostka=poz.jednostka,
                    zapisany_jako=poz.zapisany_jako,
                    typ_odpowiedzialnosci_skrot=poz.typ_skrot,
                    kolejnosc=kolejnosc,
                    dyscyplina_naukowa=poz.dyscyplina,
                    afiliuje=poz.afiliuje,
                )
                continue
            wiersz = poz.autorstwo
            wiersz.autor = autor
            wiersz.jednostka = poz.jednostka
            wiersz.typ_odpowiedzialnosci = Typ_Odpowiedzialnosci.objects.get(
                skrot=poz.typ_skrot
            )
            wiersz.zapisany_jako = poz.zapisany_jako
            wiersz.afiliuje = poz.afiliuje
            wiersz.dyscyplina_naukowa = poz.dyscyplina
            wiersz.kolejnosc = kolejnosc
            wiersz.full_clean()
            wiersz.save()
        except ValidationError as e:
            raise _z_etykieta(poz, e) from e


def opis_autorow(rekord):
    """Autorzy rekordu (stan w bazie) jako JSON."""
    wynik = []
    for w in rekord.autorzy_set.select_related(
        "autor", "jednostka", "dyscyplina_naukowa", "typ_odpowiedzialnosci"
    ).order_by("kolejnosc"):
        wynik.append(
            {
                "id_autorstwa": w.pk,
                "kolejnosc": w.kolejnosc,
                "autor": _opis_autora(w.autor),
                "jednostka": {"id": w.jednostka_id, "nazwa": str(w.jednostka)},
                "dyscyplina": (
                    {"id": w.dyscyplina_naukowa_id, "nazwa": str(w.dyscyplina_naukowa)}
                    if w.dyscyplina_naukowa_id
                    else None
                ),
                "typ_odpowiedzialnosci": w.typ_odpowiedzialnosci.skrot,
                "zapisany_jako": w.zapisany_jako,
                "afiliuje": w.afiliuje,
            }
        )
    return wynik


def roznice_autorow(przed, po):
    """Opis zmian listy autorów (po ``id_autorstwa``) — zdania dla człowieka."""
    przed_wg_id = {a["id_autorstwa"]: a for a in przed}
    po_wg_id = {a["id_autorstwa"]: a for a in po}
    zmiany = []
    for a in przed:
        if a["id_autorstwa"] not in po_wg_id:
            zmiany.append(f"usunięty: {a['zapisany_jako']} ({a['autor']['nazwa']})")
    for a in po:
        stary = przed_wg_id.get(a["id_autorstwa"])
        if stary is None:
            zmiany.append(
                f"dodany na pozycji {a['kolejnosc'] + 1}: {a['zapisany_jako']} "
                f"({a['autor']['nazwa']}, {a['jednostka']['nazwa']})"
            )
            continue
        rozne = [
            k
            for k in (
                "autor",
                "jednostka",
                "dyscyplina",
                "typ_odpowiedzialnosci",
                "zapisany_jako",
                "afiliuje",
            )
            if stary[k] != a[k]
        ]
        if rozne:
            zmiany.append(f"zmieniony {a['zapisany_jako']}: {', '.join(rozne)}")
        if stary["kolejnosc"] != a["kolejnosc"]:
            zmiany.append(
                f"przesunięty {a['zapisany_jako']}: pozycja "
                f"{stary['kolejnosc'] + 1} → {a['kolejnosc'] + 1}"
            )
    return zmiany
