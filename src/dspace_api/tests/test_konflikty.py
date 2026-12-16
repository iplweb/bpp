"""Aktualizacja itemu w DSpace: pola zarządzane przez BPP, konflikty ze
zmianami wprowadzonymi w DSpace i prace o ukrytym statusie korekty.

Testy biegną na atrapie surowego klienta ``dspace-rest-client``
(``RawDSpaceClient``), więc prawdziwa logika ``DSpaceClient.patch_item``
(GET → podmiana metadanych → PUT) jest wykonywana; atrapa trzyma item
w formacie, w jakim zwraca go DSpace REST (``place``, ``confidence``,
``language: null``)."""

import copy
import re
from unittest import mock

import pytest
from model_bakery import baker

UUID_ITEMU = "11111111-1111-1111-1111-111111111111"
UUID_KOLEKCJI = "66666666-6666-6666-6666-666666666666"
API = "https://repo/server/api"


@pytest.fixture
def fernet_key(settings):
    from cryptography.fernet import Fernet

    settings.DSPACE_CREDENTIALS_KEY = Fernet.generate_key().decode()


def _zapis_dspace(tekst):
    """Co DSpace robi z tekstem przy zapisie (``addMetadata``): Java
    ``trim()``, potem znaki sterujące poza \\t \\n \\r → spacja."""
    tekst = re.sub(r"^[\x00-\x20]+|[\x00-\x20]+$", "", tekst)
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", " ", tekst)


def _jak_z_dspace(metadane):
    """Metadane w postaci, w jakiej zwraca je DSpace REST: każda wartość
    z ``place``, brak klucza ``language`` zamiast ``None``, inna kolejność
    kluczy, tekst oczyszczony jak przy zapisie w DSpace."""
    wynik = {}
    for pole, wartosci in metadane.items():
        lista = []
        for place, w in enumerate(wartosci):
            wpis = {
                "place": place,
                "confidence": w.get("confidence", -1),
                "authority": w.get("authority"),
                "value": _zapis_dspace(w["value"]),
            }
            if w.get("language") is not None:
                wpis["language"] = w["language"]
            lista.append(wpis)
        wynik[pole] = lista
    return wynik


class AtrapaDSpace:
    """Atrapa ``RawDSpaceClient``: jeden item, GET/PUT przez ``api_get`` /
    ``api_put``, tworzenie przez ``create_item``."""

    API_ENDPOINT = API

    def __init__(self, *args, **kwargs):
        self.metadane = {}
        self.puty = []

    # --- API używane przez DSpaceClient ---------------------------------
    def authenticate(self):
        return True

    def create_item(self, parent, item):
        metadane = item.metadata if hasattr(item, "metadata") else item["metadata"]
        self.metadane = _jak_z_dspace(copy.deepcopy(metadane))
        # DSpace sam dokłada swoje pola
        self.metadane["dc.identifier.uri"] = [
            {"value": "https://repo/handle/11089/1", "place": 0, "confidence": -1}
        ]
        self.metadane["dc.date.accessioned"] = [
            {"value": "2026-01-01T00:00:00Z", "place": 0, "confidence": -1}
        ]
        return mock.Mock(uuid=UUID_ITEMU, handle="11089/1")

    def api_get(self, url, params=None):
        assert url == f"{API}/core/items/{UUID_ITEMU}", url
        return mock.Mock(
            status_code=200,
            json=lambda: {
                "uuid": UUID_ITEMU,
                "handle": "11089/1",
                "lastModified": "2026-01-01",
                "_links": {"self": {"href": url}},
                "metadata": copy.deepcopy(self.metadane),
            },
        )

    def api_put(self, url, params=None, json=None):
        self.puty.append(copy.deepcopy(json))
        self.metadane = _jak_z_dspace(
            {
                pole: [dict(w) for w in wartosci]
                for pole, wartosci in json["metadata"].items()
            }
        )
        return mock.Mock(status_code=200, text="")

    # --- edycja „ręczna” w DSpace (bibliotekarz) --------------------------
    def dopisz(self, pole, wartosc):
        lista = self.metadane.setdefault(pole, [])
        lista.append({"value": wartosc, "place": len(lista), "confidence": -1})

    def zmien(self, pole, wartosc):
        self.metadane[pole][0]["value"] = wartosc


@pytest.fixture
def atrapa():
    a = AtrapaDSpace()
    with mock.patch("dspace_api.client.RawDSpaceClient", return_value=a):
        yield a


@pytest.fixture
def uczelnia(fernet_key):
    u = baker.make("bpp.Uczelnia", dspace_aktywny=True)
    u.dspace_api_endpoint = API
    u.save()
    return u


@pytest.fixture
def artykul(uczelnia):
    from dspace_api.models import Mapowanie_DSpace

    j = baker.make("bpp.Jednostka", uczelnia=uczelnia)
    charakter = baker.make("bpp.Charakter_Formalny")
    rec = baker.make(
        "bpp.Wydawnictwo_Ciagle",
        tytul_oryginalny="Tytuł pierwszy",
        rok=2024,
        charakter_formalny=charakter,
    )
    baker.make("bpp.Wydawnictwo_Ciagle_Autor", rekord=rec, jednostka=j, kolejnosc=0)
    Mapowanie_DSpace.objects.create(
        uczelnia=uczelnia,
        charakter_formalny=charakter,
        collection_uuid=UUID_KOLEKCJI,
    )
    return rec


def _wyslij(rec, uczelnia):
    from dspace_api.eksport import eksportuj_rekord

    (wynik,) = [w for w in eksportuj_rekord(rec) if w["uczelnia"] == uczelnia]
    return wynik


def _zmien_tytul(rec, tytul):
    rec.tytul_oryginalny = tytul
    rec.save()


@pytest.mark.django_db
def test_publisher_dopisany_w_dspace_nie_jest_kasowany_przy_aktualizacji_artykulu(
    atrapa, uczelnia, artykul
):
    """``dc.publisher`` jest zmapowany (dla książek), ale artykuł go nie
    wysyła. Bibliotekarz dopisał go w DSpace — aktualizacja artykułu z BPP
    nie może go skasować; to też nie konflikt, bo BPP nigdy tego pola nie
    wysłało."""
    assert _wyslij(artykul, uczelnia)["status"] == "wyslano"
    atrapa.dopisz("dc.publisher", "Wydawnictwo dopisane w DSpace")

    _zmien_tytul(artykul, "Tytuł drugi")
    wynik = _wyslij(artykul, uczelnia)

    assert wynik["status"] == "zaktualizowano", wynik
    assert atrapa.metadane["dc.title"][0]["value"] == "Tytuł drugi"
    assert atrapa.metadane["dc.publisher"][0]["value"] == (
        "Wydawnictwo dopisane w DSpace"
    )
    # pola, które DSpace dokłada sam, też zostają
    assert "dc.identifier.uri" in atrapa.metadane


@pytest.mark.django_db
def test_skasowane_w_bpp_streszczenie_usuwane_z_dspace(atrapa, uczelnia, artykul):
    s = baker.make(
        "bpp.Wydawnictwo_Ciagle_Streszczenie",
        rekord=artykul,
        streszczenie="Streszczenie z BPP",
    )
    assert _wyslij(artykul, uczelnia)["status"] == "wyslano"
    assert "dc.description.abstract" in atrapa.metadane

    s.delete()
    wynik = _wyslij(artykul, uczelnia)

    assert wynik["status"] == "zaktualizowano", wynik
    assert "dc.description.abstract" not in atrapa.metadane


@pytest.mark.django_db
def test_brak_falszywego_konfliktu_po_formacie_dspace(atrapa, uczelnia, artykul):
    """DSpace dokłada ``place``, gubi ``language: null`` i zmienia kolejność
    kluczy — to nie jest zmiana w DSpace."""
    from dspace_api.models import SentToDSpace

    assert _wyslij(artykul, uczelnia)["status"] == "wyslano"
    _zmien_tytul(artykul, "Tytuł drugi")
    assert _wyslij(artykul, uczelnia)["status"] == "zaktualizowano"
    _zmien_tytul(artykul, "Tytuł trzeci")
    assert _wyslij(artykul, uczelnia)["status"] == "zaktualizowano"
    assert SentToDSpace.objects.get_for_rec(artykul, uczelnia).konflikt is None


@pytest.mark.django_db
def test_zmienione_w_dspace_zarzadzane_pole_daje_konflikt_bez_put(
    atrapa, uczelnia, artykul
):
    from dspace_api.models import SentToDSpace

    assert _wyslij(artykul, uczelnia)["status"] == "wyslano"
    atrapa.zmien("dc.title", "Tytuł poprawiony przez bibliotekarza")
    sent = SentToDSpace.objects.get_for_rec(artykul, uczelnia)
    wyslane_przed = sent.data_sent

    _zmien_tytul(artykul, "Tytuł drugi")
    wynik = _wyslij(artykul, uczelnia)

    assert wynik["status"] == "konflikt", wynik
    assert "dc.title" in wynik["powod"]
    assert atrapa.puty == []
    assert atrapa.metadane["dc.title"][0]["value"] == (
        "Tytuł poprawiony przez bibliotekarza"
    )
    sent.refresh_from_db()
    roznica = sent.konflikt["pola"]["dc.title"]
    assert roznica["wyslane"][0]["value"] == "Tytuł pierwszy"
    assert roznica["w_dspace"][0]["value"] == "Tytuł poprawiony przez bibliotekarza"
    assert roznica["do_wyslania"][0]["value"] == "Tytuł drugi"
    assert sent.konflikt["wykryto"]
    # konflikt to nie próba wysyłki — baza porównania zostaje
    assert sent.data_sent == wyslane_przed
    assert sent.submitted_successfully

    # kolejny automatyczny eksport też nie nadpisuje
    assert _wyslij(artykul, uczelnia)["status"] == "konflikt"
    assert atrapa.puty == []


@pytest.mark.django_db
def test_dopisana_w_dspace_wartosc_zarzadzanego_pola_to_konflikt(
    atrapa, uczelnia, artykul
):
    assert _wyslij(artykul, uczelnia)["status"] == "wyslano"
    atrapa.dopisz("dc.title", "Drugi tytuł z DSpace")

    _zmien_tytul(artykul, "Tytuł drugi")
    assert _wyslij(artykul, uczelnia)["status"] == "konflikt"
    assert atrapa.puty == []


@pytest.mark.django_db
def test_nadpisanie_konfliktu_wysyla_i_czysci_konflikt(atrapa, uczelnia, artykul):
    from dspace_api.eksport import nadpisz_konflikt
    from dspace_api.models import SentToDSpace

    assert _wyslij(artykul, uczelnia)["status"] == "wyslano"
    atrapa.zmien("dc.title", "Tytuł poprawiony przez bibliotekarza")
    _zmien_tytul(artykul, "Tytuł drugi")
    assert _wyslij(artykul, uczelnia)["status"] == "konflikt"

    sent = SentToDSpace.objects.get_for_rec(artykul, uczelnia)
    wynik = nadpisz_konflikt(sent)

    assert wynik["status"] == "zaktualizowano", wynik
    assert len(atrapa.puty) == 1
    assert atrapa.metadane["dc.title"][0]["value"] == "Tytuł drugi"
    sent.refresh_from_db()
    assert sent.konflikt is None
    assert sent.data_sent_successfully["dc.title"][0]["value"] == "Tytuł drugi"


@pytest.mark.django_db
def test_stary_rekord_bez_bazy_porownuje_z_data_sent(atrapa, uczelnia, artykul):
    """Rekord wysłany przed wprowadzeniem ``data_sent_successfully`` —
    bazą porównania jest ``data_sent`` (gdy wysyłka się udała)."""
    from dspace_api.models import SentToDSpace

    assert _wyslij(artykul, uczelnia)["status"] == "wyslano"
    SentToDSpace.objects.filter(object_id=artykul.pk).update(
        data_sent_successfully=None
    )

    _zmien_tytul(artykul, "Tytuł drugi")
    assert _wyslij(artykul, uczelnia)["status"] == "zaktualizowano"

    SentToDSpace.objects.filter(object_id=artykul.pk).update(
        data_sent_successfully=None
    )
    atrapa.zmien("dc.title", "Poprawka w DSpace")
    _zmien_tytul(artykul, "Tytuł trzeci")
    assert _wyslij(artykul, uczelnia)["status"] == "konflikt"


# --- Admin: podgląd konfliktu i potwierdzenie nadpisania --------------------


def _konflikt(atrapa, uczelnia, artykul):
    from dspace_api.models import SentToDSpace

    assert _wyslij(artykul, uczelnia)["status"] == "wyslano"
    atrapa.zmien("dc.title", "Tytuł poprawiony przez bibliotekarza")
    _zmien_tytul(artykul, "Tytuł drugi")
    assert _wyslij(artykul, uczelnia)["status"] == "konflikt"
    return SentToDSpace.objects.get_for_rec(artykul, uczelnia)


@pytest.mark.django_db
def test_admin_lista_filtruje_konflikty(atrapa, uczelnia, artykul, admin_client):
    sent = _konflikt(atrapa, uczelnia, artykul)
    url = "/admin/dspace_api/senttodspace/"

    res = admin_client.get(url, {"konflikt": "tak"})
    assert res.status_code == 200
    assert list(res.context["cl"].result_list) == [sent]

    res = admin_client.get(url, {"konflikt": "nie"})
    assert list(res.context["cl"].result_list) == []


@pytest.mark.django_db
def test_admin_podglad_konfliktu_nie_wysyla(atrapa, uczelnia, artykul, admin_client):
    sent = _konflikt(atrapa, uczelnia, artykul)

    res = admin_client.get(f"/admin/dspace_api/senttodspace/{sent.pk}/konflikt/")

    assert res.status_code == 200
    tresc = res.content.decode()
    assert "Tytuł poprawiony przez bibliotekarza" in tresc
    assert "Tytuł drugi" in tresc
    assert "Wyślij mimo zmian w DSpace (nadpisz)" in tresc
    assert atrapa.puty == []

    # strona rekordu pokazuje konflikt i prowadzi do podglądu
    res = admin_client.get(f"/admin/dspace_api/senttodspace/{sent.pk}/change/")
    assert f"/admin/dspace_api/senttodspace/{sent.pk}/konflikt/" in (
        res.content.decode()
    )


@pytest.mark.django_db
def test_admin_potwierdzenie_nadpisuje(atrapa, uczelnia, artykul, admin_client):
    sent = _konflikt(atrapa, uczelnia, artykul)
    url = f"/admin/dspace_api/senttodspace/{sent.pk}/konflikt/"

    # POST bez jawnego potwierdzenia nic nie robi
    admin_client.post(url, {})
    assert atrapa.puty == []

    res = admin_client.post(url, {"potwierdz": "1"})

    assert res.status_code == 302
    assert len(atrapa.puty) == 1
    assert atrapa.metadane["dc.title"][0]["value"] == "Tytuł drugi"
    sent.refresh_from_db()
    assert sent.konflikt is None


@pytest.mark.django_db
def test_admin_potwierdzenie_wymaga_uprawnienia_eksportu(
    atrapa, uczelnia, artykul, client
):
    from django.contrib.auth.models import Permission

    sent = _konflikt(atrapa, uczelnia, artykul)
    user = baker.make("bpp.BppUser", is_staff=True, is_active=True)
    user.user_permissions.add(
        Permission.objects.get(codename="view_senttodspace"),
        Permission.objects.get(codename="change_wydawnictwo_ciagle"),
    )
    client.force_login(user)

    res = client.post(
        f"/admin/dspace_api/senttodspace/{sent.pk}/konflikt/", {"potwierdz": "1"}
    )

    assert res.status_code == 403
    assert atrapa.puty == []


@pytest.mark.django_db
def test_akcja_wyslij_pokazuje_konflikt_z_linkiem(atrapa, uczelnia, artykul):
    from django.contrib.messages.storage.fallback import FallbackStorage
    from django.test import RequestFactory

    from bpp.models import Wydawnictwo_Ciagle
    from dspace_api.actions import wyslij_do_dspace

    sent = _konflikt(atrapa, uczelnia, artykul)
    request = RequestFactory().post("/")
    request.session = {}
    request._messages = FallbackStorage(request)
    modeladmin = mock.Mock()

    wyslij_do_dspace(
        modeladmin, request, Wydawnictwo_Ciagle.objects.filter(pk=artykul.pk)
    )

    komunikaty = " ".join(str(c.args[1]) for c in modeladmin.message_user.mock_calls)
    assert "konflikt" in komunikaty
    assert f"/admin/dspace_api/senttodspace/{sent.pk}/konflikt/" in komunikaty
    assert atrapa.puty == []


# --- Prace o statusie korekty ukrytym na stronach BPP ------------------------


def _ukryj_status(uczelnia, rec):
    baker.make(
        "bpp.Ukryj_Status_Korekty",
        uczelnia=uczelnia,
        status_korekty=rec.status_korekty,
        podglad=True,
    )


@pytest.mark.django_db
def test_praca_o_ukrytym_statusie_nie_jest_wysylana(atrapa, uczelnia, artykul, caplog):
    from dspace_api.models import SentToDSpace

    _ukryj_status(uczelnia, artykul)

    with caplog.at_level("WARNING", logger="dspace_api.eksport"):
        wynik = _wyslij(artykul, uczelnia)

    assert wynik["status"] == "wstrzymano", wynik
    assert "ukryt" in wynik["powod"]
    assert atrapa.metadane == {}
    assert not SentToDSpace.objects.filter(object_id=artykul.pk).exists()
    assert any(r.levelname == "WARNING" for r in caplog.records)


@pytest.mark.django_db
def test_praca_juz_w_dspace_o_ukrytym_statusie_nie_jest_aktualizowana(
    atrapa, uczelnia, artykul
):
    assert _wyslij(artykul, uczelnia)["status"] == "wyslano"
    _ukryj_status(uczelnia, artykul)
    _zmien_tytul(artykul, "Tytuł drugi")

    wynik = _wyslij(artykul, uczelnia)

    assert wynik["status"] == "wstrzymano", wynik
    assert "jest już w DSpace" in wynik["powod"]
    assert UUID_ITEMU in wynik["powod"]
    assert atrapa.puty == []


@pytest.mark.django_db
def test_nadpisanie_konfliktu_nie_wysyla_pracy_o_ukrytym_statusie(
    atrapa, uczelnia, artykul
):
    from dspace_api.eksport import nadpisz_konflikt

    sent = _konflikt(atrapa, uczelnia, artykul)
    _ukryj_status(uczelnia, artykul)

    assert nadpisz_konflikt(sent)["status"] == "wstrzymano"
    assert atrapa.puty == []


@pytest.mark.django_db
def test_konflikt_znika_gdy_bpp_wraca_do_wyslanych_danych(atrapa, uczelnia, artykul):
    sent = _konflikt(atrapa, uczelnia, artykul)

    _zmien_tytul(artykul, "Tytuł pierwszy")

    assert _wyslij(artykul, uczelnia)["status"] == "bez_zmian"
    sent.refresh_from_db()
    assert sent.konflikt is None
    assert atrapa.puty == []
    # zmiana bibliotekarza zostaje w DSpace
    assert atrapa.metadane["dc.title"][0]["value"] == (
        "Tytuł poprawiony przez bibliotekarza"
    )


@pytest.mark.django_db
def test_blad_po_zapisaniu_metadanych_nie_daje_falszywego_konfliktu(
    atrapa, uczelnia, artykul
):
    """PUT się udał, a błąd przyszedł później (np. przy kolekcjach) — dane
    są już w DSpace, więc następna aktualizacja nie może ich wziąć za
    zmianę w repozytorium."""
    assert _wyslij(artykul, uczelnia)["status"] == "wyslano"
    _zmien_tytul(artykul, "Tytuł drugi")
    with mock.patch(
        "dspace_api.eksport.synchronizuj_kolekcje",
        side_effect=RuntimeError("DSpace padło przy kolekcjach"),
    ):
        assert _wyslij(artykul, uczelnia)["status"] == "blad"
    assert atrapa.metadane["dc.title"][0]["value"] == "Tytuł drugi"

    _zmien_tytul(artykul, "Tytuł trzeci")
    assert _wyslij(artykul, uczelnia)["status"] == "zaktualizowano"


# --- Znaki sterujące: DSpace zamienia je na spacje -------------------------


@pytest.mark.django_db
def test_znak_sterujacy_w_tytule_nie_daje_konfliktu(atrapa, uczelnia, artykul):
    """Tytuł wklejony z PDF-a ze znakiem ``\\x0c``: DSpace zapisuje go jako
    spację. BPP wysyła już tak oczyszczony tekst, więc kolejna aktualizacja
    nie widzi fałszywego konfliktu."""
    from dspace_api.models import SentToDSpace

    _zmien_tytul(artykul, "Tytuł\x0cz PDF")
    assert _wyslij(artykul, uczelnia)["status"] == "wyslano"
    assert atrapa.metadane["dc.title"][0]["value"] == "Tytuł z PDF"
    sent = SentToDSpace.objects.get_for_rec(artykul, uczelnia)
    assert sent.data_sent["dc.title"][0]["value"] == "Tytuł z PDF"

    _zmien_tytul(artykul, "Tytuł\x0cz PDF, poprawiony")
    wynik = _wyslij(artykul, uczelnia)
    assert wynik["status"] == "zaktualizowano", wynik
    assert atrapa.metadane["dc.title"][0]["value"] == "Tytuł z PDF, poprawiony"


@pytest.mark.django_db
def test_rekord_wyslany_ze_znakiem_sterujacym_nie_daje_konfliktu(
    atrapa, uczelnia, artykul
):
    """Rekord wysłany, zanim BPP zaczęło czyścić tekst: w bazie porównania
    jest surowe ``\\x0c``, w DSpace — spacja. To nie jest zmiana w DSpace."""
    from dspace_api.models import SentToDSpace

    assert _wyslij(artykul, uczelnia)["status"] == "wyslano"
    sent = SentToDSpace.objects.get_for_rec(artykul, uczelnia)
    stare = copy.deepcopy(sent.data_sent_successfully)
    stare["dc.title"][0]["value"] = "Stary\x0ctytuł\x0c"
    SentToDSpace.objects.filter(pk=sent.pk).update(
        data_sent=stare, data_sent_successfully=stare
    )
    atrapa.zmien("dc.title", "Stary tytuł")

    _zmien_tytul(artykul, "Tytuł drugi")
    wynik = _wyslij(artykul, uczelnia)
    assert wynik["status"] == "zaktualizowano", wynik
    assert atrapa.metadane["dc.title"][0]["value"] == "Tytuł drugi"


@pytest.mark.django_db
def test_prawdziwa_zmiana_w_dspace_przy_znaku_sterujacym_to_konflikt(
    atrapa, uczelnia, artykul
):
    _zmien_tytul(artykul, "Tytuł\x0cz PDF")
    assert _wyslij(artykul, uczelnia)["status"] == "wyslano"
    atrapa.zmien("dc.title", "Tytuł z PDF-a poprawiony w DSpace")

    _zmien_tytul(artykul, "Tytuł drugi")
    wynik = _wyslij(artykul, uczelnia)
    assert wynik["status"] == "konflikt", wynik
    assert atrapa.puty == []


@pytest.mark.parametrize(
    "wejscie,wynik",
    [
        ("a\x0cb", "a b"),
        ("a\tb\nc\r\nd", "a\tb\nc\r\nd"),
        ("  \x0ctytuł\x0c\n ", "tytuł"),
        ("a\x00b\x1fc\x7fd\x85e\x9ff", "a b c d e f"),
        ("tytuł\x85", "tytuł "),
        ("a\xa0b\u2028", "a\xa0b\u2028"),
        ("\x0c \x01", ""),
        (None, None),
        (2024, 2024),
    ],
)
def test_jak_zapisze_dspace(wejscie, wynik):
    from dspace_api.pola import jak_zapisze_dspace

    assert jak_zapisze_dspace(wejscie) == wynik


def test_zbuduj_metadane_pomija_wartosc_z_samych_znakow_sterujacych():
    from dspace_api.pola import zbuduj_metadane

    wynik = zbuduj_metadane({"tytul": ["\x0c \x0c"], "doi": ["10.1/x\x0c"]})
    assert "dc.title" not in wynik
    assert wynik["dc.identifier.doi"][0]["value"] == "10.1/x"
