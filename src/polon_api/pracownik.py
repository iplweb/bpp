"""Odczyt danych pracownika z surowych odpowiedzi API POL-on.

Funkcje czytają :attr:`PolonRekord.dane` (rekord z listy pracowników)
i :attr:`PolonRekord.szczegoly` (odpowiedzi zapytań o szczegóły, patrz
:data:`polon_api.pobieranie.SZCZEGOLY_PRACOWNIKA`) i zwracają stan „na
dzień”. Struktury odpowiedzi — wg specyfikacji OpenAPI ``employees-api``
(``https://polon2.opi.org.pl/employees-api/v3/api-docs``).

Bierzemy wyłącznie dane z instytucji połączenia: grupy ``myInst…`` oraz
grupy ``otherInst…`` o ``institutionId`` równym UUID instytucji (gdy API
zwróci tam naszą instytucję).
"""

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

#: Nazwy grup stanowisk w raporcie XLSX z POL-on, których używa import
#: dyscyplin (``GRUPA_STANOWISK``) — patrz
#: :func:`import_polon.core.import_polon._determine_research_type`.
#: Etykiety z API mogą brzmieć inaczej (np. „grupa pracowników
#: badawczo-dydaktycznych”), więc sprowadzamy je do tych nazw.
GRUPY_STANOWISK = (
    ("badawczo-dydaktyczn", "Pracownik badawczo-dydaktyczny"),
    ("badawczo-techniczn", "Pracownik badawczo-techniczny"),
    ("dydaktyczn", "Pracownik dydaktyczny"),
    ("badawcz", "Pracownik badawczy"),
)


def data(wartosc) -> date | None:
    """Data z napisu ISO (``2024-10-01`` albo ``2024-10-01T…``)."""
    if not wartosc:
        return None
    if isinstance(wartosc, date):
        return wartosc
    return date.fromisoformat(str(wartosc)[:10])


def w_okresie(od, do, dzien: date) -> bool:
    od, do = data(od), data(do)
    return (od is None or od <= dzien) and (do is None or dzien <= do)


def _etykieta(wartosc):
    if isinstance(wartosc, dict):
        return wartosc.get("label") or wartosc.get("name") or wartosc.get("code")
    return wartosc


def _nasze_grupy(odpowiedz, klucz_moj, klucz_inne, instytucja_uuid):
    """Grupy (po instytucjach) dotyczące instytucji połączenia."""
    if not isinstance(odpowiedz, dict):
        return []
    grupy = []
    moja = odpowiedz.get(klucz_moj)
    if isinstance(moja, dict):
        grupy.append(moja)
    elif isinstance(moja, list):
        grupy.extend(g for g in moja if isinstance(g, dict))
    if instytucja_uuid:
        for g in odpowiedz.get(klucz_inne) or []:
            if not isinstance(g, dict):
                continue
            inst = g.get("institutionId") or (g.get("institution") or {}).get(
                "institutionId"
            )
            if inst and str(inst) == str(instytucja_uuid) and g not in grupy:
                grupy.append(g)
    return grupy


_ORCID = re.compile(r"\d{4}-\d{4}-\d{4}-\d{3}[\dX]")


def orcid(szczegoly) -> str | None:
    """ORCID z ``additionalData.orcid`` (w specyfikacji typ bez opisu —
    przyjmujemy napis albo obiekt z kluczem ``orcid``/``value``/``id``)."""
    wartosc = ((szczegoly.get("dane") or {}).get("additionalData") or {}).get("orcid")
    if isinstance(wartosc, dict):
        wartosc = wartosc.get("orcid") or wartosc.get("value") or wartosc.get("id")
    if not wartosc:
        return None
    wartosc = str(wartosc).strip()
    for prefiks in ("https://orcid.org/", "http://orcid.org/", "orcid.org/"):
        if wartosc.startswith(prefiks):
            wartosc = wartosc[len(prefiks) :]
    wartosc = wartosc.upper()
    # Tylko poprawny format ORCID — dane z zewnątrz trafiają do autora w BPP.
    return wartosc if _ORCID.fullmatch(wartosc) else None


def stopien_lub_tytul(szczegoly) -> str | None:
    """Aktualny stopień/tytuł (``additionalData.degreeOrTitle``)."""
    wartosc = ((szczegoly.get("dane") or {}).get("additionalData") or {}).get(
        "degreeOrTitle"
    )
    return str(wartosc).strip() if wartosc else None


def _okresy_zatrudnienia(szczegoly) -> list[tuple]:
    """``(od, do)`` wszystkich zatrudnień w instytucji. Bieżące:
    ``fromDate``/``toDate``; archiwalne (``instArchiveEmployments``):
    ``dateFrom``/``dateTo``."""
    okresy = []
    for z in szczegoly.get("zatrudnienia") or []:
        if isinstance(z, dict):
            okresy.append((z.get("fromDate"), z.get("toDate")))
    archiwalne = szczegoly.get("zatrudnienia_archiwalne") or {}
    if isinstance(archiwalne, dict):
        for z in archiwalne.get("instArchiveEmployments") or []:
            if isinstance(z, dict):
                okresy.append((z.get("dateFrom"), z.get("dateTo")))
    return [(data(od), data(do)) for od, do in okresy]


def ostatnie_zatrudnienie(szczegoly):
    """``(od, do)`` zatrudnienia, które trwa albo skończyło się najpóźniej."""
    return max(
        _okresy_zatrudnienia(szczegoly),
        key=lambda o: (o[1] or date.max, o[0] or date.min),
        default=None,
    )


def zatrudnienie_na_dzien(szczegoly, dzien: date):
    """``(od, do)`` zatrudnienia w instytucji obejmującego ``dzien`` albo
    ``None``."""
    pasujace = [o for o in _okresy_zatrudnienia(szczegoly) if w_okresie(*o, dzien)]
    if not pasujace:
        return None
    return max(pasujace, key=lambda o: o[0] or date.min)


def _warunki(szczegoly, instytucja_uuid):
    for klucz in ("warunki_zatrudnienia", "warunki_zatrudnienia_archiwalne"):
        for grupa in _nasze_grupy(
            szczegoly.get(klucz),
            "myInstEmploymentConditions",
            "otherInstEmploymentConditions",
            instytucja_uuid,
        ):
            for w in grupa.get("conditions") or []:
                if isinstance(w, dict):
                    yield w


def wymiar_etatu(warunek) -> Decimal | None:
    licznik = warunek.get("workingHoursNumerator")
    mianownik = warunek.get("workingHoursDenominator")
    if licznik is not None and mianownik:
        return (Decimal(licznik) / Decimal(mianownik)).quantize(Decimal("0.01"))
    if warunek.get("workHours") == "FULL":
        return Decimal("1.00")
    return None


def grupa_stanowisk(warunek) -> str | None:
    """Grupa stanowisk z warunków zatrudnienia, w nazewnictwie raportu XLSX."""
    etykieta = _etykieta(
        ((warunek.get("position") or {}).get("positionGroup") or {}) or None
    )
    if not etykieta:
        return None
    male = str(etykieta).lower()
    for fragment, nazwa in GRUPY_STANOWISK:
        if fragment in male:
            return nazwa
    return str(etykieta)


def stanowisko(warunek) -> str | None:
    return _etykieta(warunek.get("position")) or warunek.get("otherPosition")


@dataclass
class WarunkiNaDzien:
    #: czy w tym dniu obowiązują jakiekolwiek warunki zatrudnienia
    sa: bool = False
    #: same uproszczone warunki (w POL-on m.in. inne osoby prowadzące zajęcia)
    uproszczone: bool = False
    wymiar_etatu: Decimal | None = None
    #: grupa w nazewnictwie raportu XLSX (patrz :data:`GRUPY_STANOWISK`)
    grupa_stanowisk: str | None = None
    #: grupa tak, jak podało ją API
    grupa_etykieta: str | None = None
    stanowisko: str | None = None


def warunki_na_dzien(szczegoly, dzien: date, instytucja_uuid=None) -> WarunkiNaDzien:
    """Suma wymiaru etatu warunków zatrudnienia obowiązujących w ``dzien``;
    grupa stanowisk i stanowisko — z warunku o największym etacie."""
    pasujace = [
        w
        for w in _warunki(szczegoly, instytucja_uuid)
        if w_okresie(w.get("dateFrom"), w.get("dateTo"), dzien)
    ]
    if not pasujace:
        return WarunkiNaDzien()
    etaty = [wymiar_etatu(w) for w in pasujace]
    znane = [e for e in etaty if e is not None]
    glowny = max(zip(etaty, pasujace, strict=True), key=lambda p: p[0] or 0)[1]
    return WarunkiNaDzien(
        sa=True,
        uproszczone=all(w.get("isSimple") is True for w in pasujace),
        wymiar_etatu=sum(znane) if znane else None,
        grupa_stanowisk=grupa_stanowisk(glowny),
        grupa_etykieta=_etykieta(
            ((glowny.get("position") or {}).get("positionGroup") or {}) or None
        ),
        stanowisko=stanowisko(glowny),
    )


@dataclass
class DyscyplinyNaDzien:
    #: oświadczenie o dyscyplinach: (nazwa, kod) pierwszej i drugiej
    dyscyplina1: tuple | None = None
    dyscyplina2: tuple | None = None
    procent1: int | None = None
    #: oświadczenie o zaliczeniu do liczby N: lista (nazwa, kod)
    n: list = field(default_factory=list)
    oswiadczenie_od: date | None = None


def _oswiadczenia_dyscyplin(szczegoly, instytucja_uuid):
    for klucz in ("oswiadczenia_dyscypliny", "oswiadczenia_dyscypliny_archiwalne"):
        for grupa in _nasze_grupy(
            szczegoly.get(klucz),
            "myInstDisciplineStatement",
            "otherInstDisciplineStatements",
            instytucja_uuid,
        ):
            for o in grupa.get("disciplineStatements") or []:
                if isinstance(o, dict):
                    yield o


def _oswiadczenia_n(szczegoly):
    # Grupy oświadczeń N nie mają ``institutionId`` — tylko ``myInst…``.
    for klucz in ("oswiadczenia_n", "oswiadczenia_n_archiwalne"):
        for grupa in _nasze_grupy(
            szczegoly.get(klucz), "myInstNStatement", "otherInstNStatements", None
        ):
            for o in grupa.get("nStatements") or []:
                if isinstance(o, dict):
                    yield o


def _dyscyplina(o, klucz):
    d = (o.get(klucz) or {}).get("discipline")
    if not isinstance(d, dict) or not (d.get("label") or d.get("code")):
        return None
    return (d.get("label"), d.get("code"))


def dyscypliny_na_dzien(szczegoly, dzien: date, instytucja_uuid=None):
    """Oświadczenie o dyscyplinach (z udziałem procentowym obowiązującym
    w ``dzien``) i oświadczenie o zaliczeniu do liczby N na ``dzien``."""
    wynik = DyscyplinyNaDzien()
    obowiazujace = []
    for o in _oswiadczenia_dyscyplin(szczegoly, instytucja_uuid):
        okres = o.get("employmentPeriod") or {}
        if w_okresie(o.get("statementFrom"), o.get("statementTo"), dzien) and (
            w_okresie(okres.get("employmentFrom"), okres.get("employmentTo"), dzien)
        ):
            obowiazujace.append(o)
    if obowiazujace:
        o = max(obowiazujace, key=lambda x: data(x.get("statementFrom")) or date.min)
        wynik.oswiadczenie_od = data(o.get("statementFrom"))
        wynik.dyscyplina1 = _dyscyplina(o, "discipline1")
        wynik.dyscyplina2 = _dyscyplina(o, "discipline2")
        udzialy = sorted(
            (
                p
                for p in o.get("participations") or []
                if isinstance(p, dict) and p.get("discipline1Percentage") is not None
            ),
            key=lambda p: data(p.get("fromDate")) or date.min,
        )
        dotychczasowe = [
            p for p in udzialy if (data(p.get("fromDate")) or date.min) <= dzien
        ]
        if dotychczasowe:
            wynik.procent1 = dotychczasowe[-1]["discipline1Percentage"]
        elif udzialy:
            wynik.procent1 = udzialy[0]["discipline1Percentage"]
        elif wynik.dyscyplina1 and not wynik.dyscyplina2:
            wynik.procent1 = 100

    n = [
        o
        for o in _oswiadczenia_n(szczegoly)
        if w_okresie(o.get("statementFrom"), o.get("statementTo"), dzien)
    ]
    if n:
        o = max(n, key=lambda x: data(x.get("statementFrom")) or date.min)
        wynik.n = [
            (d.get("disciplineName"), d.get("disciplineCode"))
            for d in o.get("disciplines") or []
            if isinstance(d, dict)
            and (d.get("disciplineName") or d.get("disciplineCode"))
        ]
    return wynik


def funkcje_na_dzien(szczegoly, dzien: date, instytucja_uuid=None) -> list[dict]:
    """Funkcje kierownicze pełnione w ``dzien`` (``function``,
    ``functionScope``, ``functionStartDate``, ``functionEndDate``)."""
    wynik, widziane = [], set()
    for grupa in _nasze_grupy(
        szczegoly.get("funkcje"),
        "myInstManagerialFunctions",
        "managerialFunctions",
        instytucja_uuid,
    ):
        for f in grupa.get("functions") or []:
            if not isinstance(f, dict) or not f.get("function"):
                continue
            klucz = f.get("id") or (f.get("function"), f.get("functionStartDate"))
            if klucz in widziane:
                continue
            widziane.add(klucz)
            if w_okresie(f.get("functionStartDate"), f.get("functionEndDate"), dzien):
                wynik.append(f)
    return wynik


def imiona_nazwisko(dane, szczegoly) -> tuple[str, str, str]:
    """(imię, drugie imię, nazwisko) — z rekordu listy, a gdy brak, ze
    szczegółów (``personalData``)."""
    osobowe = (szczegoly.get("dane") or {}).get("personalData") or {}
    imie = dane.get("name") or osobowe.get("name") or ""
    drugie = dane.get("secondName") or osobowe.get("otherNames") or ""
    nazwisko = dane.get("surname") or osobowe.get("surname") or ""
    prefiks = dane.get("surnamePrefix") or osobowe.get("surnamePrefix")
    if prefiks:
        nazwisko = f"{prefiks} {nazwisko}"
    return imie.strip(), drugie.strip(), nazwisko.strip()
