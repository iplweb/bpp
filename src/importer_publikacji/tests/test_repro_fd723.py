"""FD#723: „przypięta na profilu instytucji” w „Wzbogać z PBN”.

Oznaczenie brało się wyłącznie z kopii profilu instytucji (V1), która powstaje
przy pełnym pobieraniu danych z PBN. Prac wysłanych do PBN później w niej nie
ma, więc wersja przypięta w PBN nie dostawała oznaczenia. Wpis „Publikacji
instytucji V2” (odświeżany przy wysyłce) ma aktualną wersję — teraz ma
pierwszeństwo. Testy nie łączą się z PBN.
"""

from datetime import timedelta
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from django.utils import timezone
from model_bakery import baker

from importer_publikacji.tests.test_fd518_wersje_pbn import (
    HASH_1,
    HASH_2,
    HASH_3,
    UID,
    _przypnij,
    _url,
    _wersja,
    publikacja_pbn,  # noqa: F401 (fixture)
    rekord,  # noqa: F401 (fixture)
)
from importer_publikacji.wzbogacanie import zrodla
from pbn_api.exceptions import AccessDeniedException
from pbn_api.models import Institution, PublikacjaInstytucji_V2

pytestmark = pytest.mark.django_db

UUID_V2 = "9a517820-3031-444a-b8bd-0937edfd231b"


def _instytucja(uczelnia):
    if uczelnia.pbn_uid_id is None:
        uczelnia.pbn_uid = baker.make(Institution)
        uczelnia.save()
    return uczelnia.pbn_uid_id


def _wpis_v2(institution_id, wersja, uuid=UUID_V2):
    return {
        "uuid": uuid,
        "objectId": UID,
        "institutionId": institution_id,
        "versionHash": wersja,
        "title": "Dobry tytuł pracy",
    }


def _profil_v2(uczelnia, publikacja_pbn, wersja, uuid=UUID_V2):  # noqa: F811
    return PublikacjaInstytucji_V2.objects.create(
        uuid=uuid,
        objectId=publikacja_pbn,
        json_data=_wpis_v2(_instytucja(uczelnia), wersja, uuid),
    )


def _oznaczone(publikacja_pbn, uczelnia):  # noqa: F811
    return [
        w.identyfikator
        for w in zrodla.wersje_pbn(publikacja_pbn, uczelnia)
        if w.przypieta
    ]


def test_przypieta_z_v2_gdy_brak_kopii_profilu(rekord, uczelnia, publikacja_pbn):  # noqa: F811
    """Przypadek ze zgłoszenia: praca wysłana do PBN po ostatnim pełnym
    pobraniu profilu — jest tylko wpis V2."""
    _profil_v2(uczelnia, publikacja_pbn, HASH_3)

    assert _oznaczone(publikacja_pbn, uczelnia) == [HASH_3]
    dane = zrodla.pobierz_z_pbn(rekord, uczelnia)
    assert dane.wersja.oznaczenia == [
        "najnowsza w PBN",
        "przypięta na profilu instytucji",
    ]


def test_v2_ma_pierwszenstwo_przed_nieaktualna_kopia_profilu(
    rekord,  # noqa: F811
    uczelnia,
    publikacja_pbn,  # noqa: F811
):
    _przypnij(uczelnia, publikacja_pbn, HASH_1)
    _profil_v2(uczelnia, publikacja_pbn, HASH_2)

    assert _oznaczone(publikacja_pbn, uczelnia) == [HASH_2]
    assert zrodla.pobierz_z_pbn(rekord, uczelnia).wersja.identyfikator == HASH_2


def test_v2_innej_instytucji_nie_oznacza_wersji(uczelnia, publikacja_pbn):  # noqa: F811
    """Instalacja wielouczelniana: profil innej uczelni się nie liczy."""
    _instytucja(uczelnia)
    PublikacjaInstytucji_V2.objects.create(
        uuid=UUID_V2,
        objectId=publikacja_pbn,
        json_data=_wpis_v2(baker.make(Institution).pk, HASH_2),
    )

    assert _oznaczone(publikacja_pbn, uczelnia) == []


def test_bez_v2_zostaje_kopia_profilu(uczelnia, publikacja_pbn):  # noqa: F811
    _przypnij(uczelnia, publikacja_pbn, HASH_1)

    assert _oznaczone(publikacja_pbn, uczelnia) == [HASH_1]


# --- „Odśwież z PBN” ---------------------------------------------------------


@pytest.fixture
def redaktor_w_pbn(admin_user, uczelnia):
    admin_user.zapisz_pbn_token(uczelnia, "tok" + "en-testowy")
    return admin_user


def _klient(mocker, uczelnia, wpisy):
    client = MagicMock(spec=["get_publication_by_id", "get_institution_publication_v2"])
    client.get_publication_by_id.return_value = {
        "mongoId": UID,
        "status": "ACTIVE",
        "verificationLevel": "VERIFIED",
        "verified": True,
        "versions": [_wersja(HASH_3, "2024-03-01T09:00:00+00:00", biezaca=True)],
    }
    client.get_institution_publication_v2.return_value = wpisy
    fabryka = mocker.patch.object(
        zrodla, "_klient_pbn_bez_ponowien", return_value=client
    )
    return client, fabryka


def test_odswiez_pobiera_wersje_przypieta_z_profilu(
    admin_client,
    redaktor_w_pbn,
    rekord,  # noqa: F811
    uczelnia,
    publikacja_pbn,  # noqa: F811
    mocker,
):
    inst = _instytucja(uczelnia)
    client, fabryka = _klient(mocker, uczelnia, [_wpis_v2(inst, HASH_3)])

    res = admin_client.post(_url(rekord), {"odswiez": "1"}, follow=True)

    client.get_institution_publication_v2.assert_called_once_with(objectId=UID)
    assert fabryka.call_args.kwargs["pbn_token"] == redaktor_w_pbn.pbn_token_dla(
        uczelnia
    )
    wpis = PublikacjaInstytucji_V2.objects.get(objectId=publikacja_pbn)
    assert wpis.json_data["versionHash"] == HASH_3
    assert wpis.uczelnia == uczelnia
    assert "przypięta na profilu instytucji" in res.content.decode()


def test_odswiez_bez_logowania_do_pbn_nie_pyta_o_profil(
    admin_client,
    rekord,  # noqa: F811
    uczelnia,
    mocker,
):
    _instytucja(uczelnia)
    client, _ = _klient(mocker, uczelnia, [])

    res = admin_client.post(_url(rekord), {"odswiez": "1"}, follow=True)

    client.get_publication_by_id.assert_called_once()
    client.get_institution_publication_v2.assert_not_called()
    assert "zaloguj się do PBN" in res.content.decode()


def test_odswiez_z_wygaslym_tokenem_nie_pyta_o_profil(
    admin_client,
    redaktor_w_pbn,
    rekord,  # noqa: F811
    uczelnia,
    mocker,
):
    redaktor_w_pbn.zapisz_pbn_token(
        uczelnia, "tok" + "en-testowy", timezone.now() - timedelta(days=30)
    )
    _instytucja(uczelnia)
    client, _ = _klient(mocker, uczelnia, [])

    admin_client.post(_url(rekord), {"odswiez": "1"}, follow=True)

    client.get_institution_publication_v2.assert_not_called()


def test_blad_profilu_nie_psuje_odswiezenia_publikacji(
    admin_client,
    redaktor_w_pbn,
    rekord,  # noqa: F811
    uczelnia,
    publikacja_pbn,  # noqa: F811
    mocker,
):
    _instytucja(uczelnia)
    _profil_v2(uczelnia, publikacja_pbn, HASH_2)
    client, _ = _klient(mocker, uczelnia, [])
    client.get_institution_publication_v2.side_effect = AccessDeniedException(
        "/x", "odmowa"
    )

    res = admin_client.post(_url(rekord), {"odswiez": "1"}, follow=True)

    tresc = res.content.decode()
    assert "Pobrano aktualne dane z PBN" in tresc
    assert "oznaczenie może być nieaktualne" in tresc
    # Poprzedni wpis profilu zostaje.
    assert PublikacjaInstytucji_V2.objects.get().json_data["versionHash"] == HASH_2


def test_transport_bez_tokenu_nie_autoryzuje_interaktywnie(uczelnia):
    """Domyślna autoryzacja PBN czeka na wklejenie adresu w konsoli
    (``input()``) — w widoku zawiesiłaby obsługę żądania."""
    uczelnia.pbn_app_name = "aplikacja"
    uczelnia.pbn_app_token = "taj" + "ne"
    uczelnia.save()
    transport = zrodla._klient_pbn_bez_ponowien(uczelnia).transport

    with pytest.raises(AccessDeniedException):
        transport.authorize(transport.base_url, "aplikacja", "x")


def test_pusta_odpowiedz_profilu_niczego_nie_kasuje(
    admin_client,
    redaktor_w_pbn,
    rekord,  # noqa: F811
    uczelnia,
    publikacja_pbn,  # noqa: F811
    mocker,
):
    """PBN tworzy wpis profilu z opóźnieniem po wysyłce — brak wpisu nie
    musi znaczyć, że publikację zdjęto z profilu."""
    _przypnij(uczelnia, publikacja_pbn, HASH_1)
    _profil_v2(uczelnia, publikacja_pbn, HASH_2)
    _klient(mocker, uczelnia, [])

    res = admin_client.post(_url(rekord), {"odswiez": "1"}, follow=True)

    assert "nie zwrócił wpisu tej publikacji" in res.content.decode()
    assert PublikacjaInstytucji_V2.objects.count() == 1
    assert _oznaczone(publikacja_pbn, uczelnia) == [HASH_2]


def test_nowy_uuid_wpisu_zastepuje_stary(
    admin_client,
    redaktor_w_pbn,
    rekord,  # noqa: F811
    uczelnia,
    publikacja_pbn,  # noqa: F811
    mocker,
):
    _profil_v2(uczelnia, publikacja_pbn, HASH_2)
    nowy = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
    _klient(mocker, uczelnia, [_wpis_v2(uczelnia.pbn_uid_id, HASH_3, uuid=nowy)])

    admin_client.post(_url(rekord), {"odswiez": "1"}, follow=True)

    assert [str(w.uuid) for w in PublikacjaInstytucji_V2.objects.all()] == [nowy]
    assert _oznaczone(publikacja_pbn, uczelnia) == [HASH_3]


def test_wpis_innej_publikacji_z_pbn_jest_pomijany(
    admin_client,
    redaktor_w_pbn,
    rekord,  # noqa: F811
    uczelnia,
    mocker,
):
    obcy = _wpis_v2(_instytucja(uczelnia), HASH_3)
    obcy["objectId"] = "5e709189878c28a04737ffff"
    _klient(mocker, uczelnia, [obcy])

    admin_client.post(_url(rekord), {"odswiez": "1"}, follow=True)

    assert not PublikacjaInstytucji_V2.objects.exists()


@pytest.mark.parametrize(
    "wadliwy",
    [{"objectId": UID}, {"uuid": "abc", "objectId": UID}, "tekst"],
    ids=["bez-uuid", "zly-uuid", "nie-slownik"],
)
def test_wadliwa_odpowiedz_profilu_zostawia_dane(
    admin_client,
    redaktor_w_pbn,
    rekord,  # noqa: F811
    uczelnia,
    publikacja_pbn,  # noqa: F811
    mocker,
    wadliwy,
):
    _profil_v2(uczelnia, publikacja_pbn, HASH_2)
    _klient(mocker, uczelnia, [wadliwy])

    res = admin_client.post(_url(rekord), {"odswiez": "1"}, follow=True)

    assert res.status_code == 200
    assert "oznaczenie może być nieaktualne" in res.content.decode()
    assert PublikacjaInstytucji_V2.objects.get().json_data["versionHash"] == HASH_2


def test_nowy_uuid_nie_kasuje_wpisow_innej_uczelni_ani_publikacji(
    admin_client,
    redaktor_w_pbn,
    rekord,  # noqa: F811
    uczelnia,
    publikacja_pbn,  # noqa: F811
    mocker,
):
    from pbn_api.models import Publication

    _profil_v2(uczelnia, publikacja_pbn, HASH_2)
    inna_uczelnia = PublikacjaInstytucji_V2.objects.create(
        uuid="bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
        objectId=publikacja_pbn,
        json_data=_wpis_v2(baker.make(Institution).pk, HASH_1),
    )
    inna_praca = PublikacjaInstytucji_V2.objects.create(
        uuid="cccccccc-cccc-4ccc-8ccc-cccccccccccc",
        objectId=Publication.objects.create(mongoId="5e709189878c28a04737eeee"),
        json_data=_wpis_v2(uczelnia.pbn_uid_id, HASH_1),
    )
    nowy = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
    _klient(mocker, uczelnia, [_wpis_v2(uczelnia.pbn_uid_id, HASH_3, uuid=nowy)])

    admin_client.post(_url(rekord), {"odswiez": "1"}, follow=True)

    assert set(PublikacjaInstytucji_V2.objects.values_list("uuid", flat=True)) == {
        UUID(str(inna_uczelnia.uuid)),
        UUID(str(inna_praca.uuid)),
        UUID(nowy),
    }


def test_nietypowa_odpowiedz_przy_pobieraniu_publikacji_nie_daje_500(
    admin_client,
    rekord,  # noqa: F811
    mocker,
):
    client, _ = _klient(mocker, None, [])
    client.get_publication_by_id.side_effect = KeyError("message")

    res = admin_client.post(_url(rekord), {"odswiez": "1"}, follow=True)

    assert res.status_code == 200
    assert "Nie udało się pobrać aktualnych danych z PBN" in res.content.decode()


def test_nietypowa_odpowiedz_pbn_nie_daje_bledu_500(
    admin_client,
    redaktor_w_pbn,
    rekord,  # noqa: F811
    uczelnia,
    mocker,
):
    _instytucja(uczelnia)
    client, _ = _klient(mocker, uczelnia, [])
    client.get_institution_publication_v2.side_effect = KeyError("message")

    res = admin_client.post(_url(rekord), {"odswiez": "1"}, follow=True)

    assert res.status_code == 200
    assert "oznaczenie może być nieaktualne" in res.content.decode()
