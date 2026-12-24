"""Atrapa HTTP dla testów klienta POL-on — bez prawdziwych danych i tokenów.

Wartości „tokenów” są sklejane z kawałków, żeby skaner sekretów nie brał
ich za prawdziwe (patrz CLAUDE.md, sekcja Tests).
"""

import json

import requests
from polon2_client import TOKEN_URL


def tok(nazwa):
    return "atrapa-" + "tokena-" + nazwa


class FakeResponse:
    """Odpowiedź HTTP dla klienta ``polon2_client`` (od 0.3 czyta treść
    strumieniowo, z limitem rozmiaru: ``headers``, ``iter_content``,
    ``close``)."""

    def __init__(self, status_code=200, dane=None, text=None):
        self.status_code = status_code
        self._dane = dane
        self.text = text if text is not None else json.dumps(dane)
        self.headers = {}
        self.encoding = "utf-8"

    @property
    def content(self):
        return self.text.encode("utf-8")

    def iter_content(self, chunk_size=1, decode_unicode=False):
        tresc = self.content
        for i in range(0, len(tresc), chunk_size or len(tresc) or 1):
            yield tresc[i : i + (chunk_size or len(tresc))]

    def close(self):
        pass

    def json(self):
        if self._dane is None:
            raise ValueError("brak JSON")
        return self._dane


class FakeSession:
    """Kolejka odpowiedzi; zapisuje wszystkie wywołania."""

    def __init__(self, *odpowiedzi):
        self.odpowiedzi = list(odpowiedzi)
        self.wywolania = []

    def _nastepna(self, metoda, url, **kw):
        self.wywolania.append({"metoda": metoda, "url": url, **kw})
        if not self.odpowiedzi:
            raise AssertionError(f"Nieoczekiwane zapytanie {metoda} {url}")
        odp = self.odpowiedzi.pop(0)
        if isinstance(odp, Exception):
            raise odp
        return odp

    def post(self, url, **kw):
        return self._nastepna("POST", url, **kw)

    def get(self, url, **kw):
        return self._nastepna("GET", url, **kw)

    @property
    def zapytania_api(self):
        return [w for w in self.wywolania if w["url"] != TOKEN_URL]

    @property
    def zapytania_tokena(self):
        return [w for w in self.wywolania if w["url"] == TOKEN_URL]


def odpowiedz_tokena(nazwa="1", refresh_expires_in=2592000):
    return FakeResponse(
        200,
        {
            "access_token": tok("access-" + nazwa),
            "expires_in": 900,
            "refresh_token": tok("refresh-" + nazwa),
            "refresh_expires_in": refresh_expires_in,
            "token_type": "Bearer",
        },
    )


def blad_sieci():
    return requests.ConnectionError("odmowa połączenia")


class TrasySession(FakeSession):
    """Atrapa odpowiadająca wg końcówki adresu (zapytania o szczegóły idą
    w kolejności, której test nie musi znać). Zapytania o token — z kolejki
    ``tokeny``; nieznany adres → HTTP 404."""

    def __init__(self, trasy, *tokeny):
        super().__init__(*tokeny)
        self.trasy = trasy

    def get(self, url, **kw):
        self.wywolania.append({"metoda": "GET", "url": url, **kw})
        for koncowka, odp in self.trasy.items():
            if url.endswith(koncowka):
                return odp() if callable(odp) else odp
        return FakeResponse(404, ["Podana strona nie istnieje w systemie."])


def szczegoly_pracownika(
    *,
    orcid="0000-0002-1825-0097",
    tytul="dr hab.",
    zatrudniony_od="2015-10-01",
    zatrudniony_do=None,
    grupa="pracownik badawczo-dydaktyczny",
    licznik=1,
    mianownik=1,
    stanowisko="profesor uczelni",
    dyscyplina1=("memetyka stosowana", "DS010101"),
    dyscyplina2=("druga dyscyplina", "DS010102"),
    udzialy=(("2019-10-01", 60), ("2024-10-01", 75)),
    oswiadczenie_od="2019-10-01",
    n=True,
    funkcja=None,
    instytucja="00000000-0000-4000-0000-000000000002",
):
    """Szczegóły pracownika w kształcie odpowiedzi ``employees-api``
    (bez prawdziwych danych)."""
    oswiadczenie = {
        "disciplineStatementId": "s1",
        "statementFrom": oswiadczenie_od,
        "discipline1": {
            "discipline": {"label": dyscyplina1[0], "code": dyscyplina1[1]}
        },
        "participations": [
            {
                "fromDate": od,
                "discipline1Percentage": p,
                "discipline2Percentage": 100 - p,
            }
            for od, p in udzialy
        ],
        "employmentPeriod": {"employmentFrom": zatrudniony_od},
    }
    if dyscyplina2:
        oswiadczenie["discipline2"] = {
            "discipline": {"label": dyscyplina2[0], "code": dyscyplina2[1]}
        }
    n_dyscypliny = [
        {"disciplineName": dyscyplina1[0], "disciplineCode": dyscyplina1[1]}
    ]
    if dyscyplina2:
        n_dyscypliny.insert(
            0, {"disciplineName": dyscyplina2[0], "disciplineCode": dyscyplina2[1]}
        )
    return {
        "dane": {
            "personalData": {"name": "Jan", "surname": "Nowak"},
            "additionalData": {"orcid": orcid, "degreeOrTitle": tytul},
        },
        "zatrudnienia": [
            {
                "employmentId": "z1",
                "institutionId": instytucja,
                "fromDate": zatrudniony_od,
                "toDate": zatrudniony_do,
            }
        ],
        "zatrudnienia_archiwalne": {"instArchiveEmployments": []},
        "warunki_zatrudnienia_archiwalne": {},
        "oswiadczenia_dyscypliny_archiwalne": {},
        "oswiadczenia_n_archiwalne": {},
        "warunki_zatrudnienia": {
            "myInstEmploymentConditions": [
                {
                    "employmentData": {"employmentId": "z1"},
                    "conditions": [
                        {
                            "conditionId": "w1",
                            "dateFrom": zatrudniony_od,
                            "dateTo": zatrudniony_do,
                            "position": {
                                "label": stanowisko,
                                "positionGroup": {"label": grupa},
                            },
                            "workingHoursNumerator": licznik,
                            "workingHoursDenominator": mianownik,
                        }
                    ],
                }
            ]
        },
        "oswiadczenia_dyscypliny": {
            "myInstDisciplineStatement": {
                "institutionId": instytucja,
                "disciplineStatements": [oswiadczenie] if dyscyplina1 else [],
            }
        },
        "oswiadczenia_n": {
            "myInstNStatement": {
                "nStatements": (
                    [
                        {
                            "nStatementId": "n1",
                            "statementFrom": oswiadczenie_od,
                            "disciplines": n_dyscypliny,
                        }
                    ]
                    if n
                    else []
                )
            }
        },
        "funkcje": {
            "myInstManagerialFunctions": {
                "functions": (
                    [
                        {
                            "id": "f1",
                            "function": funkcja,
                            "functionStartDate": "2020-09-01",
                        }
                    ]
                    if funkcja
                    else []
                )
            }
        },
    }


def jednostka_polon(uuid, nazwa, dzieci=(), **pola):
    """Jednostka z odpowiedzi ``GET /{rodzaj-instytucji}/{uuid}/units``
    (``institutions-api``, schemat ``UnitDetailsDto`` z OpenAPI): wszystkie
    pola ze specyfikacji, dzieci w ``childUnits``. Wartości ``kind``
    i ``status`` są przykładowe — specyfikacja podaje je jako zwykły tekst."""
    dane = {
        "name": nazwa,
        "creationDate": "2019-10-01",
        "www": None,
        "phoneNumber": None,
        "email": None,
        "country": "Polska",
        "voivodeship": "mazowieckie",
        "city": "Warszawa",
        "postalCode": "01-629",
        "street": "ul. Testowa",
        "buildingNumber": "1",
        "apartmentNumber": None,
        "status": "ACTIVE",
        "uuid": uuid,
        "kind": "INSTITUTION_UNIT",
        "parentUuid": None,
        "mainInstitutionUuid": None,
        "liquidationDate": None,
        "childUnits": list(dzieci),
    }
    dane.update(pola)
    return dane
