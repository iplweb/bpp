from polon_api.dane_osobowe import usun_dane_identyfikacyjne

PESEL = "4405140" + "1359"


def test_usuwa_pesel_i_numer_dokumentu_pracownika():
    rekord = {
        "employeeId": "e-1",
        "name": "Jan",
        "surname": "Kowalski",
        "birthYear": 1944,
        "pesel": PESEL,
        "number": "ABC" + "123456",
        "documentType": "ID_CARD",
        "documentCountry": "PL",
    }
    wynik = usun_dane_identyfikacyjne(rekord)
    assert wynik == {
        "employeeId": "e-1",
        "name": "Jan",
        "surname": "Kowalski",
        "birthYear": 1944,
        "documentType": "ID_CARD",
        "documentCountry": "PL",
    }
    # Oryginał nietknięty (zwracamy kopię).
    assert rekord["pesel"] == PESEL


def test_usuwa_na_kazdym_poziomie_zagniezdzenia():
    rekord = {
        "achievementId": "a-1",
        "authors": [
            {"authorId": "x", "pesel": PESEL, "documentNumber": "D" + "1"},
            {"authorId": "y", "authorPesel": PESEL},
        ],
        "statement": {"peselOrDocumentNumber": PESEL, "peselList": [PESEL]},
        "document": {"identificationDocumentNumber": "P" + "9", "kraj": "PL"},
        "documentList": [{"number": "Z" + "1"}],
    }
    wynik = usun_dane_identyfikacyjne(rekord)
    assert PESEL not in str(wynik)
    assert wynik == {
        "achievementId": "a-1",
        "authors": [{"authorId": "x"}, {"authorId": "y"}],
        "statement": {},
        "document": {"kraj": "PL"},
    }


def test_number_bez_documentType_zostaje():
    rekord = {"page": {"number": 3, "size": 20}, "number": "nr-umowy"}
    assert usun_dane_identyfikacyjne(rekord) == rekord
