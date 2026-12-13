import datetime
from unittest import mock

import pytest
import requests
from django.contrib.admin.sites import AdminSite
from django.core.exceptions import ValidationError
from django.test import RequestFactory
from model_bakery import baker

from dspace_api.pola import DOMYSLNE_POLA, mapowanie_pol_dla, zbuduj_metadane


def _w(*wartosci):
    return [
        {"value": v, "language": None, "authority": None, "confidence": -1}
        for v in wartosci
    ]


@pytest.fixture
def fernet_key(settings):
    from cryptography.fernet import Fernet

    settings.DSPACE_CREDENTIALS_KEY = Fernet.generate_key().decode()


@pytest.fixture
def ciagle_pelne(db):
    jezyk = baker.make("bpp.Jezyk", skrot="en")
    zrodlo = baker.make("bpp.Zrodlo", nazwa="Czasopismo X")
    rec = baker.make(
        "bpp.Wydawnictwo_Ciagle",
        tytul_oryginalny="Tytuł",
        rok=2024,
        jezyk=jezyk,
        doi="10.1/abc",
        issn="1234-5678",
        e_issn="8765-4321",
        www="https://example.org/platny",
        public_www="https://example.org/wolny",
        zrodlo=zrodlo,
        slowa_kluczowe_eng=["kw1"],
    )
    rec.slowa_kluczowe.add("słowo")
    baker.make(
        "bpp.Wydawnictwo_Ciagle_Streszczenie", rekord=rec, streszczenie="Abstrakt"
    )
    autor = baker.make("bpp.Autor", nazwisko="Kowalski", imiona="Jan")
    baker.make("bpp.Wydawnictwo_Ciagle_Autor", rekord=rec, autor=autor, kolejnosc=0)
    return rec


# --- Zgodność wstecz: bez konfiguracji wynik identyczny jak przed zmianą ----


@pytest.mark.django_db
def test_ciagle_bez_konfiguracji_identyczny_jak_dotad(ciagle_pelne):
    from dspace_api.adapters import adapter_for

    u = baker.make("bpp.Uczelnia")
    adapter = adapter_for(ciagle_pelne)
    oczekiwane = {
        "dc.title": _w("Tytuł"),
        "dc.date.issued": _w("2024"),
        "dc.description.abstract": _w("Abstrakt"),
        "dc.identifier.doi": _w("10.1/abc"),
        "dc.language.iso": _w("en"),
        "dc.type": _w("article"),
        "dc.subject": _w("słowo", "kw1"),
        "dc.contributor.author": _w("Kowalski, Jan"),
        "dc.identifier.issn": _w("1234-5678"),
        "dc.relation.ispartof": _w(str(ciagle_pelne.zrodlo)),
    }
    assert adapter.to_dspace_dict() == oczekiwane
    assert adapter.to_dspace_dict(mapowanie_pol_dla(u)) == oczekiwane


@pytest.mark.django_db
def test_zwarte_bez_konfiguracji_identyczny_jak_dotad():
    from dspace_api.adapters import adapter_for

    rec = baker.make(
        "bpp.Wydawnictwo_Zwarte",
        tytul_oryginalny="Książka",
        rok=2020,
        isbn="978-83-0",
        e_isbn="978-83-1",
        issn="1111-2222",
        wydawca_opis="Wydawnictwo Y",
        jezyk=baker.make("bpp.Jezyk", skrot=""),
    )
    # język bez skrótu → domyślny język uczelni
    assert adapter_for(rec, domyslny_jezyk="pl").to_dspace_dict() == {
        "dc.title": _w("Książka"),
        "dc.date.issued": _w("2020"),
        "dc.language.iso": _w("pl"),
        "dc.type": _w("book"),
        "dc.identifier.isbn": _w("978-83-0"),
        "dc.publisher": _w("Wydawnictwo Y"),
    }


@pytest.mark.django_db
def test_patent_bez_konfiguracji_identyczny_jak_dotad():
    from dspace_api.adapters import adapter_for

    rec = baker.make(
        "bpp.Patent",
        tytul_oryginalny="Wynalazek",
        rok=2022,
        numer_prawa_wylacznego="PL 1",
        numer_zgloszenia="P.2",
        data_zgloszenia=datetime.date(2021, 5, 6),
    )
    d = adapter_for(rec).to_dspace_dict()
    assert d["dc.identifier"] == _w("PL 1")
    assert d["dc.identifier.other"] == _w("P.2")
    assert d["dc.date.submitted"] == _w("2021-05-06")
    assert d["dc.type"] == _w("patent")


@pytest.mark.django_db
def test_praca_doktorska_bez_konfiguracji_identyczny_jak_dotad():
    from dspace_api.adapters import adapter_for

    autor = baker.make("bpp.Autor", nazwisko="Nowak", imiona="Anna")
    promotor = baker.make("bpp.Autor", nazwisko="Promotor", imiona="Piotr")
    rec = baker.make(
        "bpp.Praca_Doktorska",
        tytul_oryginalny="Doktorat",
        rok=2019,
        autor=autor,
        promotor=promotor,
        isbn="978-1",
    )
    d = adapter_for(rec).to_dspace_dict()
    assert d["dc.contributor.author"] == _w("Nowak, Anna")
    assert d["dc.contributor.advisor"] == _w("Promotor, Piotr")
    assert d["dc.type"] == _w("doctoralThesis")
    # ISBN prac dyplomowych nie był i nie jest wysyłany
    assert "dc.identifier.isbn" not in d


def test_domyslne_pola_dodatkowe_nie_sa_wysylane():
    for zrodlo in ("www", "public_www", "e_issn", "e_isbn", "pubmed_id", "strony"):
        assert DOMYSLNE_POLA[zrodlo] is None
    assert zbuduj_metadane({"www": ["https://x"]}) == {}


# --- Konfiguracja per uczelnia ----------------------------------------------


@pytest.mark.django_db
def test_zmiana_pola_wylaczenie_i_pole_dodatkowe(ciagle_pelne):
    from dspace_api.adapters import adapter_for
    from dspace_api.models import Mapowanie_Pola_DSpace

    u = baker.make("bpp.Uczelnia")
    Mapowanie_Pola_DSpace.objects.create(
        uczelnia=u, zrodlo="doi", pole_dspace="dc.identifier.other"
    )
    Mapowanie_Pola_DSpace.objects.create(
        uczelnia=u, zrodlo="slowa_kluczowe", wlaczone=False
    )
    Mapowanie_Pola_DSpace.objects.create(
        uczelnia=u, zrodlo="public_www", pole_dspace="dc.identifier.uri"
    )
    # Wiersz wyłączony z wpisanym polem — i tak nie wysyłamy.
    Mapowanie_Pola_DSpace.objects.create(
        uczelnia=u, zrodlo="www", pole_dspace="dc.identifier.uri", wlaczone=False
    )

    d = adapter_for(ciagle_pelne).to_dspace_dict(mapowanie_pol_dla(u))

    assert "dc.identifier.doi" not in d
    assert d["dc.identifier.other"] == _w("10.1/abc")
    assert "dc.subject" not in d
    assert d["dc.identifier.uri"] == _w("https://example.org/wolny")
    # pozostałe bez zmian
    assert d["dc.title"] == _w("Tytuł")


@pytest.mark.django_db
def test_mapowanie_innej_uczelni_nie_wplywa():
    from dspace_api.models import Mapowanie_Pola_DSpace

    u1 = baker.make("bpp.Uczelnia")
    u2 = baker.make("bpp.Uczelnia")
    Mapowanie_Pola_DSpace.objects.create(uczelnia=u1, zrodlo="tytul", wlaczone=False)
    assert mapowanie_pol_dla(u1)["tytul"] is None
    # adres_bpp: bez rejestru pól DSpace domyślne pole nie jest wysyłane
    assert mapowanie_pol_dla(u2) == dict(DOMYSLNE_POLA, adres_bpp=None)


def test_dwa_zrodla_w_jednym_polu_w_kolejnosci_listy():
    mapowanie = dict(DOMYSLNE_POLA, e_issn="dc.identifier.issn")
    d = zbuduj_metadane({"e_issn": ["E"], "issn": ["P"]}, mapowanie)
    assert d["dc.identifier.issn"] == _w("P", "E")


@pytest.mark.parametrize(
    "pole", ["dc.title", "dc.identifier.uri", "local.pole-x.kwal_1", "dcterms.abstract"]
)
@pytest.mark.django_db
def test_walidacja_nazwy_pola_ok(pole):
    from dspace_api.models import Mapowanie_Pola_DSpace

    u = baker.make("bpp.Uczelnia")
    Mapowanie_Pola_DSpace(uczelnia=u, zrodlo="tytul", pole_dspace=pole).full_clean()


@pytest.mark.parametrize(
    "pole", ["dc", "dc.", "dc.title.a.b", "dc title", "dc,title", "a" * 33 + ".x"]
)
@pytest.mark.django_db
def test_walidacja_nazwy_pola_zla(pole):
    from dspace_api.models import Mapowanie_Pola_DSpace

    u = baker.make("bpp.Uczelnia")
    with pytest.raises(ValidationError) as e:
        Mapowanie_Pola_DSpace(uczelnia=u, zrodlo="tytul", pole_dspace=pole).full_clean()
    assert "pole_dspace" in e.value.message_dict


@pytest.mark.django_db
def test_wlaczone_bez_pola_to_blad_wylaczone_bez_pola_ok():
    from dspace_api.models import Mapowanie_Pola_DSpace

    u = baker.make("bpp.Uczelnia")
    with pytest.raises(ValidationError):
        Mapowanie_Pola_DSpace(uczelnia=u, zrodlo="tytul").full_clean()
    Mapowanie_Pola_DSpace(uczelnia=u, zrodlo="tytul", wlaczone=False).full_clean()


@pytest.mark.django_db
def test_eksport_uzywa_mapowania_uczelni(fernet_key):
    from dspace_api.eksport import eksportuj_rekord
    from dspace_api.models import Mapowanie_DSpace, Mapowanie_Pola_DSpace

    u = baker.make("bpp.Uczelnia", dspace_aktywny=True)
    u.dspace_api_endpoint = "https://repo/server/api"
    u.save()
    j = baker.make("bpp.Jednostka", uczelnia=u)
    charakter = baker.make("bpp.Charakter_Formalny")
    rec = baker.make(
        "bpp.Wydawnictwo_Ciagle",
        tytul_oryginalny="T",
        rok=2024,
        charakter_formalny=charakter,
        www="https://example.org/a",
    )
    baker.make("bpp.Wydawnictwo_Ciagle_Autor", rekord=rec, jednostka=j, kolejnosc=0)
    Mapowanie_DSpace.objects.create(
        uczelnia=u,
        charakter_formalny=charakter,
        collection_uuid="66666666-6666-6666-6666-666666666666",
    )
    Mapowanie_Pola_DSpace.objects.create(uczelnia=u, zrodlo="rok", wlaczone=False)
    Mapowanie_Pola_DSpace.objects.create(
        uczelnia=u, zrodlo="www", pole_dspace="dc.identifier.uri"
    )

    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        client.create_item.return_value = ("77777777-7777-7777-7777-777777777777", "")
        client.fetch_handle.return_value = ""
        wyniki = eksportuj_rekord(rec)

    assert wyniki[0]["status"] == "wyslano"
    dc = client.create_item.call_args.args[1]
    assert "dc.date.issued" not in dc
    assert dc["dc.identifier.uri"] == _w("https://example.org/a")


# --- Rejestr metadanych DSpace ----------------------------------------------


class _Odp:
    def __init__(self, dane, status=200):
        self._dane = dane
        self.status_code = status
        self.text = ""

    def json(self):
        return self._dane


@pytest.mark.django_db
def test_fetch_metadata_fields_stronicowanie(fernet_key):
    from dspace_api.client import DSpaceClient

    u = baker.make("bpp.Uczelnia", dspace_api_username="")
    u.dspace_api_endpoint = "https://repo/server/api"
    api = u.dspace_api_endpoint
    odpowiedzi = {
        f"{api}/core/metadataschemas": _Odp(
            {"_embedded": {"metadataschemas": [{"prefix": "dc"}, {"prefix": "local"}]}}
        ),
        f"{api}/core/metadatafields/search/bySchema": None,
    }
    strony_dc = [
        _Odp(
            {
                "_embedded": {
                    "metadatafields": [
                        {"element": "title", "qualifier": None},
                        {"element": "identifier", "qualifier": "uri"},
                    ]
                },
                "_links": {"next": {"href": "https://repo/next-dc"}},
            }
        ),
    ]

    def api_get(url, params=None, **kw):
        if url == "https://repo/next-dc":
            return _Odp(
                {
                    "_embedded": {
                        "metadatafields": [{"element": "date", "qualifier": "x"}]
                    }
                }
            )
        if url.endswith("bySchema"):
            if params["schema"] == "dc":
                return strony_dc[0]
            return _Odp({"_embedded": {"metadatafields": [{"element": "pole"}]}})
        return odpowiedzi[url]

    klient = DSpaceClient(u)
    with mock.patch.object(klient._raw, "api_get", side_effect=api_get):
        pola = klient.fetch_metadata_fields()
    assert pola == {"dc.title", "dc.identifier.uri", "dc.date.x", "local.pole"}


@pytest.mark.django_db
def test_fetch_metadata_fields_blad_http(fernet_key):
    from dspace_api.client import DSpaceApiError, DSpaceClient

    u = baker.make("bpp.Uczelnia", dspace_api_username="")
    u.dspace_api_endpoint = "https://repo/server/api"
    klient = DSpaceClient(u)
    with mock.patch.object(klient._raw, "api_get", return_value=_Odp({}, 500)):
        with pytest.raises(DSpaceApiError):
            klient.fetch_metadata_fields()


@pytest.mark.django_db
def test_fetch_metadata_fields_bez_logowania_gdy_rejestr_publiczny(fernet_key):
    """Uczelnia ma login API, ale rejestr jest publiczny — nie logujemy się,
    więc odrzucone logowanie nie blokuje podpowiedzi ani sprawdzania pól."""
    from dspace_api.client import DSpaceClient

    u = baker.make("bpp.Uczelnia", dspace_api_username="api@uczelnia.pl")
    u.dspace_api_endpoint = "https://repo/server/api"

    def api_get(url, params=None, **kw):
        if url.endswith("metadataschemas"):
            return _Odp({"_embedded": {"metadataschemas": [{"prefix": "dc"}]}})
        return _Odp({"_embedded": {"metadatafields": [{"element": "title"}]}})

    klient = DSpaceClient(u)
    with (
        mock.patch.object(klient._raw, "api_get", side_effect=api_get),
        mock.patch.object(klient._raw, "authenticate") as logowanie,
    ):
        assert klient.fetch_metadata_fields() == {"dc.title"}
    logowanie.assert_not_called()


@pytest.mark.django_db
def test_fetch_metadata_fields_loguje_gdy_dspace_odmawia(fernet_key):
    from dspace_api.client import DSpaceClient

    u = baker.make("bpp.Uczelnia", dspace_api_username="api@uczelnia.pl")
    u.dspace_api_endpoint = "https://repo/server/api"
    zalogowany = {"tak": False}

    def api_get(url, params=None, **kw):
        if not zalogowany["tak"]:
            return _Odp({}, 401)
        if url.endswith("metadataschemas"):
            return _Odp({"_embedded": {"metadataschemas": [{"prefix": "dc"}]}})
        return _Odp({"_embedded": {"metadatafields": [{"element": "title"}]}})

    def authenticate(*a, **kw):
        zalogowany["tak"] = True
        return True

    klient = DSpaceClient(u)
    with (
        mock.patch.object(klient._raw, "api_get", side_effect=api_get),
        mock.patch.object(klient._raw, "authenticate", side_effect=authenticate),
    ):
        assert klient.fetch_metadata_fields() == {"dc.title"}
    assert zalogowany["tak"]


# --- Inline w adminie uczelni -----------------------------------------------


def _formset(uczelnia, dane, user):
    from dspace_api.admin_inlines import Mapowanie_Pola_DSpaceInline

    inline = Mapowanie_Pola_DSpaceInline(type(uczelnia), AdminSite())
    req = RequestFactory().post("/")
    req.user = user
    FormSet = inline.get_formset(req, uczelnia)
    prefix = FormSet.get_default_prefix()
    data = {
        f"{prefix}-TOTAL_FORMS": str(len(dane)),
        f"{prefix}-INITIAL_FORMS": "0",
        f"{prefix}-MIN_NUM_FORMS": "0",
        f"{prefix}-MAX_NUM_FORMS": "1000",
    }
    for i, wiersz in enumerate(dane):
        for k, v in wiersz.items():
            data[f"{prefix}-{i}-{k}"] = v
    return FormSet(data, instance=uczelnia), req


@pytest.fixture
def uczelnia_z_dspace(fernet_key):
    u = baker.make("bpp.Uczelnia")
    u.dspace_api_endpoint = "https://repo/server/api"
    u.save()
    return u


def _zapisz_rejestr(uczelnia, pola, adres=None):
    from django.utils import timezone

    from dspace_api.models import Rejestr_Pol_DSpace

    return Rejestr_Pol_DSpace.objects.create(
        uczelnia=uczelnia,
        adres_api=adres or uczelnia.dspace_api_endpoint,
        pola=sorted(pola),
        pobrano=timezone.now(),
    )


@pytest.fixture
def bez_sieci():
    """Pobranie rejestru z DSpace — w testach, które go nie oczekują,
    sprawdzamy, że nie nastąpiło."""
    with mock.patch(
        "dspace_api.rejestr.DSpaceClient.fetch_metadata_fields",
        side_effect=AssertionError("nie wolno odpytywać DSpace"),
    ) as pobranie:
        yield pobranie


@pytest.mark.django_db
def test_inline_pole_spoza_rejestru_blokuje_zapis(
    uczelnia_z_dspace, admin_user, bez_sieci
):
    """Pole spoza zapisanej listy blokuje zapis z podpowiedzią o przycisku
    „Autoryzuj ponownie” — bez automatycznego odświeżania rejestru."""
    _zapisz_rejestr(uczelnia_z_dspace, {"dc.identifier.uri"})
    fs, _ = _formset(
        uczelnia_z_dspace,
        [{"zrodlo": "www", "pole_dspace": "dc.nie.ma", "wlaczone": "on"}],
        admin_user,
    )
    assert not fs.is_valid()
    blad = str(fs.forms[0].errors["pole_dspace"])
    assert "rejestrze" in blad
    assert "rejestr pobrano" in blad
    assert "Autoryzuj ponownie" in blad
    bez_sieci.assert_not_called()


@pytest.mark.django_db
def test_inline_pole_z_rejestru_ok_bez_zapytania_do_dspace(
    uczelnia_z_dspace, admin_user, bez_sieci
):
    _zapisz_rejestr(uczelnia_z_dspace, {"dc.identifier.uri"})
    fs, _ = _formset(
        uczelnia_z_dspace,
        [{"zrodlo": "www", "pole_dspace": "dc.identifier.uri", "wlaczone": "on"}],
        admin_user,
    )
    assert fs.is_valid(), fs.errors
    bez_sieci.assert_not_called()


@pytest.mark.django_db
def test_inline_brak_zapisanego_rejestru_pobiera_i_zapisuje(
    uczelnia_z_dspace, admin_user
):
    """Instalacja bez zapisanej listy: pobranie przy pierwszej potrzebie,
    potem już z bazy."""
    from dspace_api.models import Rejestr_Pol_DSpace

    dane = [{"zrodlo": "www", "pole_dspace": "dc.identifier.uri", "wlaczone": "on"}]
    fs, _ = _formset(uczelnia_z_dspace, dane, admin_user)
    with mock.patch(
        "dspace_api.rejestr.DSpaceClient.fetch_metadata_fields",
        return_value={"dc.identifier.uri", "dc.title"},
    ) as pobranie:
        assert fs.is_valid(), fs.errors
        fs2, _ = _formset(uczelnia_z_dspace, dane, admin_user)
        assert fs2.is_valid(), fs2.errors
    assert pobranie.call_count == 1
    rejestr = Rejestr_Pol_DSpace.objects.get(uczelnia=uczelnia_z_dspace)
    assert rejestr.pola == ["dc.identifier.uri", "dc.title"]
    assert rejestr.adres_api == "https://repo/server/api"


@pytest.mark.django_db
def test_inline_rejestr_z_innego_adresu_nie_jest_uzywany(uczelnia_z_dspace, admin_user):
    _zapisz_rejestr(uczelnia_z_dspace, {"dc.title"}, adres="https://stare/api")
    fs, _ = _formset(
        uczelnia_z_dspace,
        [{"zrodlo": "www", "pole_dspace": "local.nowe", "wlaczone": "on"}],
        admin_user,
    )
    with mock.patch(
        "dspace_api.rejestr.DSpaceClient.fetch_metadata_fields",
        return_value={"local.nowe"},
    ) as pobranie:
        assert fs.is_valid(), fs.errors
    assert pobranie.call_count == 1


@pytest.mark.django_db
def test_inline_brak_polaczenia_ostrzega_i_nie_blokuje(uczelnia_z_dspace, admin_user):
    fs, req = _formset(
        uczelnia_z_dspace,
        [{"zrodlo": "www", "pole_dspace": "dc.identifier.uri", "wlaczone": "on"}],
        admin_user,
    )
    with (
        mock.patch(
            "dspace_api.rejestr.DSpaceClient.fetch_metadata_fields",
            side_effect=requests.ConnectionError("brak sieci"),
        ),
        mock.patch("dspace_api.admin_inlines.messages.warning") as warning,
    ):
        assert fs.is_valid(), fs.errors
    warning.assert_called_once()
    assert "Nie udało się sprawdzić" in warning.call_args.args[1]


@pytest.mark.django_db
def test_inline_nieoczekiwany_wyjatek_nie_jest_polykany(uczelnia_z_dspace, admin_user):
    fs, _ = _formset(
        uczelnia_z_dspace,
        [{"zrodlo": "www", "pole_dspace": "dc.identifier.uri", "wlaczone": "on"}],
        admin_user,
    )
    with mock.patch(
        "dspace_api.admin_inlines.rejestr_uczelni",
        side_effect=KeyError("bug"),
    ):
        with pytest.raises(KeyError):
            fs.is_valid()


@pytest.mark.django_db
def test_inline_wylaczone_pole_nie_odpytuje_dspace(uczelnia_z_dspace, admin_user):
    fs, _ = _formset(uczelnia_z_dspace, [{"zrodlo": "tytul"}], admin_user)
    with mock.patch("dspace_api.admin_inlines.rejestr_uczelni") as rejestr:
        assert fs.is_valid(), fs.errors
    rejestr.assert_not_called()


@pytest.mark.django_db
def test_inline_tylko_dla_superuzytkownika(admin_user, normal_django_user):
    from bpp.admin.uczelnia import UczelniaAdmin
    from bpp.models import Uczelnia
    from dspace_api.admin_inlines import Mapowanie_Pola_DSpaceInline

    ma = UczelniaAdmin(Uczelnia, AdminSite())
    u = baker.make("bpp.Uczelnia")
    req = RequestFactory().get("/")
    req.user = admin_user
    assert Mapowanie_Pola_DSpaceInline in ma.get_inlines(req, u)
    req.user = normal_django_user
    assert Mapowanie_Pola_DSpaceInline not in ma.get_inlines(req, u)


# --- Endpoint z listą pól ----------------------------------------------------


@pytest.mark.django_db
def test_metadatafields_endpoint_czyta_z_bazy(
    uczelnia_z_dspace, admin_client, bez_sieci
):
    from django.urls import reverse

    _zapisz_rejestr(uczelnia_z_dspace, {"dc.title", "dc.identifier.uri"})
    url = reverse("admin:dspace_api_mapowanie_dspace_metadatafields")
    r = admin_client.get(url, {"uczelnia": uczelnia_z_dspace.pk})
    assert r.json() == {"fields": ["dc.identifier.uri", "dc.title"]}
    bez_sieci.assert_not_called()

    assert admin_client.get(url, {"uczelnia": "999999"}).status_code == 404


@pytest.mark.django_db
def test_metadatafields_endpoint_bez_zapisanej_listy(uczelnia_z_dspace, admin_client):
    from django.urls import reverse

    from dspace_api.models import Rejestr_Pol_DSpace

    url = reverse("admin:dspace_api_mapowanie_dspace_metadatafields")
    with mock.patch(
        "dspace_api.rejestr.DSpaceClient.fetch_metadata_fields",
        side_effect=requests.Timeout(),
    ):
        r = admin_client.get(url, {"uczelnia": uczelnia_z_dspace.pk})
    assert r.status_code == 200
    assert r.json()["fields"] == [] and "rejestru" in r.json()["error"]

    with mock.patch(
        "dspace_api.rejestr.DSpaceClient.fetch_metadata_fields",
        return_value={"dc.title"},
    ):
        r = admin_client.get(url, {"uczelnia": uczelnia_z_dspace.pk})
    assert r.json() == {"fields": ["dc.title"]}
    assert Rejestr_Pol_DSpace.objects.get(uczelnia=uczelnia_z_dspace).pola == [
        "dc.title"
    ]


@pytest.mark.django_db
def test_metadatafields_endpoint_bez_uprawnien(
    uczelnia_z_dspace, client, django_user_model
):
    from django.urls import reverse

    user = django_user_model.objects.create_user(
        username="redaktor", password="x" + "y", is_staff=True
    )
    client.force_login(user)
    url = reverse("admin:dspace_api_mapowanie_dspace_metadatafields")
    r = client.get(url, {"uczelnia": uczelnia_z_dspace.pk})
    assert r.status_code == 403


@pytest.mark.django_db
def test_formularz_uczelni_pokazuje_mapowanie_pol(uczelnia_z_dspace, admin_client):
    from django.urls import reverse

    from dspace_api.models import Mapowanie_Pola_DSpace

    Mapowanie_Pola_DSpace.objects.create(
        uczelnia=uczelnia_z_dspace, zrodlo="www", pole_dspace="dc.identifier.uri"
    )
    r = admin_client.get(
        reverse("admin:bpp_uczelnia_change", args=[uczelnia_z_dspace.pk])
    )
    tresc = r.content.decode()
    assert "Mapowanie pól BPP → DSpace" in tresc
    assert "dspace-metadatafield-picker" in tresc
    assert "dspace_api/dspace_metadatafield_picker." in tresc
