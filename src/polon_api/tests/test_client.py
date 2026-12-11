from datetime import timedelta

import pytest
from django.utils import timezone

from polon_api.client import (
    CLIENT_ID,
    TOKEN_URL,
    PolonClient,
    Tokeny,
    elementy_strony,
    odswiez_token,
    zaloguj,
)
from polon_api.exceptions import (
    PolonBladLogowania,
    PolonBladPolaczenia,
    PolonBrakUprawnien,
    PolonNieznanyFormat,
    PolonWymaganePonowneLogowanie,
)

from .atrapy import FakeResponse, FakeSession, blad_sieci, odpowiedz_tokena, tok

INSTYTUCJA = "00000000-0000-4000-0000-000000000001"


def _klient(session, **kw):
    kw.setdefault("instytucja_uuid", INSTYTUCJA)
    return PolonClient("prod", tok("refresh-0"), session=session, **kw)


def test_zaloguj_wysyla_totp_i_offline_access():
    s = FakeSession(odpowiedz_tokena())
    tokeny = zaloguj("uzytkownik", "has" + "lo", "123456", session=s)

    (w,) = s.wywolania
    assert w["url"] == TOKEN_URL
    assert w["data"] == {
        "grant_type": "password",
        "client_id": CLIENT_ID,
        "username": "uzytkownik",
        "password": "has" + "lo",
        "totp": "123456",
        "scope": "openid offline_access",
    }
    assert w["timeout"]
    assert tokeny.refresh_token == tok("refresh-1")
    assert tokeny.access_token == tok("access-1")
    assert (
        timedelta(days=29)
        < tokeny.refresh_wygasa - timezone.now()
        <= timedelta(days=30)
    )


def test_zaloguj_zle_dane():
    s = FakeSession(
        FakeResponse(
            401,
            {
                "error": "invalid_grant",
                "error_description": "Invalid user credentials",
            },
        )
    )
    with pytest.raises(PolonBladLogowania, match="Invalid user credentials"):
        zaloguj("u", "h", "000000", session=s)


def test_zaloguj_blad_sieci():
    with pytest.raises(PolonBladPolaczenia):
        zaloguj("u", "h", "000000", session=FakeSession(blad_sieci()))


def test_odswiez_token():
    s = FakeSession(odpowiedz_tokena("2", refresh_expires_in=0))
    tokeny = odswiez_token(tok("refresh-1"), session=s)
    assert s.wywolania[0]["data"] == {
        "grant_type": "refresh_token",
        "client_id": CLIENT_ID,
        "refresh_token": tok("refresh-1"),
    }
    assert tokeny.refresh_token == tok("refresh-2")
    # refresh_expires_in = 0 → nie znamy daty wygaśnięcia.
    assert tokeny.refresh_wygasa is None


def test_odswiez_token_wygasly():
    s = FakeSession(
        FakeResponse(
            400, {"error": "invalid_grant", "error_description": "Offline session"}
        )
    )
    with pytest.raises(PolonWymaganePonowneLogowanie):
        odswiez_token(tok("refresh-1"), session=s)


def test_odswiez_bez_tokena():
    with pytest.raises(PolonWymaganePonowneLogowanie):
        odswiez_token("", session=FakeSession())


def test_get_naglowki_i_odswiezenie_na_starcie():
    zapisane = []
    s = FakeSession(odpowiedz_tokena(), FakeResponse(200, {"ok": True}))
    k = _klient(s, przy_odswiezeniu=zapisane.append)

    assert k.get("employees-api/v1.0/getMainInstitution") == {"ok": True}

    (api,) = s.zapytania_api
    assert (
        api["url"] == "https://polon2.opi.org.pl/employees-api/v1.0/getMainInstitution"
    )
    assert api["headers"]["Authorization"] == "Bearer " + tok("access-1")
    assert api["headers"]["institution"] == INSTYTUCJA
    assert api["timeout"]
    assert [t.refresh_token for t in zapisane] == [tok("refresh-1")]


def test_get_401_odswieza_token_i_ponawia():
    zapisane = []
    waznego = Tokeny(
        tok("access-stary"),
        timezone.now() + timedelta(minutes=10),
        tok("refresh-0"),
        None,
    )
    s = FakeSession(
        FakeResponse(401, {"error": "unauthorized"}),
        odpowiedz_tokena("2"),
        FakeResponse(200, {"ok": 1}),
    )
    k = _klient(s, przy_odswiezeniu=zapisane.append, tokeny=waznego)

    assert k.get("employees-api/x") == {"ok": 1}
    pierwsze, drugie = s.zapytania_api
    assert pierwsze["headers"]["Authorization"] == "Bearer " + tok("access-stary")
    assert drugie["headers"]["Authorization"] == "Bearer " + tok("access-2")
    assert len(s.zapytania_tokena) == 1
    assert [t.refresh_token for t in zapisane] == [tok("refresh-2")]
    assert k.refresh_token == tok("refresh-2")


def test_get_401_po_odswiezeniu_to_brak_uprawnien():
    s = FakeSession(
        odpowiedz_tokena(),
        FakeResponse(401, {}),
        odpowiedz_tokena("2"),
        FakeResponse(401, {}),
    )
    with pytest.raises(PolonBrakUprawnien):
        _klient(s).get("employees-api/x")


def test_get_403():
    s = FakeSession(odpowiedz_tokena(), FakeResponse(403, {"error": "forbidden"}))
    with pytest.raises(PolonBrakUprawnien) as e:
        _klient(s).get("patents-api/patents")
    assert e.value.status_code == 403


def test_get_wymaga_instytucji():
    s = FakeSession(odpowiedz_tokena())
    with pytest.raises(ValueError, match="instytucj"):
        _klient(s, instytucja_uuid=None).get("employees-api/x")


def test_get_blad_sieci():
    s = FakeSession(odpowiedz_tokena(), blad_sieci())
    with pytest.raises(PolonBladPolaczenia):
        _klient(s).get("employees-api/x")


def test_instytucje_bez_naglowka_institution():
    s = FakeSession(
        odpowiedz_tokena(),
        FakeResponse(
            200,
            {
                "_embedded": {
                    "institutionDataResources": [
                        {"institutionId": INSTYTUCJA, "name": "Uczelnia Testowa"},
                    ]
                }
            },
        ),
    )
    assert _klient(s, instytucja_uuid=None).instytucje() == [
        {"id": INSTYTUCJA, "nazwa": "Uczelnia Testowa"}
    ]
    (api,) = s.zapytania_api
    assert "institution" not in api["headers"]
    assert api["url"].endswith("users-api/auth/institutionsWhereUserHasActiveRoles")


def _strona(elementy, numer, liczba_stron):
    return FakeResponse(
        200,
        {
            "content": elementy,
            "page": {
                "size": 2,
                "number": numer,
                "totalPages": liczba_stron,
                "totalElements": 5,
            },
        },
    )


def test_stronicuj_do_ostatniej_strony():
    s = FakeSession(
        odpowiedz_tokena(),
        _strona([{"id": 1}, {"id": 2}], 0, 3),
        _strona([{"id": 3}, {"id": 4}], 1, 3),
        _strona([{"id": 5}], 2, 3),
    )
    strony = list(
        _klient(s).stronicuj("employees-api/v2.0/employees/find", {"a": 1}, 2)
    )

    assert [len(st.elementy) for st in strony] == [2, 2, 1]
    assert [w["params"] for w in s.zapytania_api] == [
        {"a": 1, "page": 0, "size": 2},
        {"a": 1, "page": 1, "size": 2},
        {"a": 1, "page": 2, "size": 2},
    ]
    # Jeden token na całe stronicowanie.
    assert len(s.zapytania_tokena) == 1


def test_stronicuj_bez_liczby_stron_konczy_na_niepelnej():
    s = FakeSession(
        odpowiedz_tokena(),
        FakeResponse(200, [{"id": 1}, {"id": 2}]),
    )
    # Sama lista = jedna strona.
    assert len(list(_klient(s).stronicuj("x", rozmiar_strony=2))) == 1


def test_elementy_strony_formaty():
    hal = {
        "_embedded": {"patentListItems": [{"id": "p1"}]},
        "page": {"totalPages": 4, "totalElements": 31},
    }
    assert elementy_strony(hal) == ([{"id": "p1"}], 4, 31)

    arts = {
        "content": [{"achievementId": "a"}],
        "total": 41,
        "pageable": {"pageSize": 20},
    }
    assert elementy_strony(arts) == ([{"achievementId": "a"}], 3, 41)

    pusta_hal = {"page": {"totalPages": 0, "totalElements": 0}}
    assert elementy_strony(pusta_hal) == ([], 0, 0)

    with pytest.raises(PolonNieznanyFormat):
        elementy_strony({"cos": "innego"})
