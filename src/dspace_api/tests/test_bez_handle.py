"""Repozytorium bez handle (``Uczelnia.dspace_uzywa_handle`` odznaczone):
BPP nie zapisuje ani nie pokazuje handle, a link do rekordu składa z UUID
(``{repo}/items/{uuid}``). UUID jest też zapasowym źródłem linku, gdy handle
wysłanego rekordu nie jest znany."""

from unittest import mock

import pytest
from django import forms
from django.contrib.contenttypes.models import ContentType
from model_bakery import baker

API = "https://repo.example/server/api"
UUID = "11111111-1111-1111-1111-111111111111"
KOLEKCJA = "66666666-6666-6666-6666-666666666666"


@pytest.fixture
def uczelnia(settings):
    from cryptography.fernet import Fernet

    settings.DSPACE_CREDENTIALS_KEY = Fernet.generate_key().decode()
    u = baker.make("bpp.Uczelnia", dspace_aktywny=True)
    u.dspace_api_endpoint = API
    u.save()
    return u


@pytest.fixture
def bez_handle(uczelnia):
    uczelnia.dspace_uzywa_handle = False
    uczelnia.save()
    return uczelnia


def _wyslany(rec, uczelnia, handle="", dspace_uuid=UUID):
    from dspace_api.models import SentToDSpace

    SentToDSpace.objects.create_or_update_before_upload(rec, uczelnia, {"x": 1})
    SentToDSpace.objects.mark_as_successful(
        rec, uczelnia, dspace_uuid=dspace_uuid, dspace_handle=handle
    )
    return SentToDSpace.objects.get_for_rec(rec, uczelnia)


def _rekord_do_wysylki(uczelnia):
    from dspace_api.models import Mapowanie_DSpace

    charakter = baker.make("bpp.Charakter_Formalny")
    rec = baker.make(
        "bpp.Wydawnictwo_Ciagle",
        tytul_oryginalny="T",
        rok=2024,
        charakter_formalny=charakter,
    )
    j = baker.make("bpp.Jednostka", uczelnia=uczelnia)
    baker.make("bpp.Wydawnictwo_Ciagle_Autor", rekord=rec, jednostka=j, kolejnosc=0)
    Mapowanie_DSpace.objects.create(
        uczelnia=uczelnia, charakter_formalny=charakter, collection_uuid=KOLEKCJA
    )
    return rec


@pytest.mark.django_db
def test_domyslnie_repozytorium_uzywa_handle():
    from bpp.models import Uczelnia

    assert Uczelnia._meta.get_field("dspace_uzywa_handle").default is True


# --- Linki ---------------------------------------------------------------------


@pytest.mark.django_db
def test_wysylka_bez_handle_ma_link_z_uuid(uczelnia):
    """Repozytorium używa handle, ale handle wysłanego rekordu nie jest znany
    — link powstaje z UUID itemu."""
    from dspace_api.links import public_url_for_sent

    sent = _wyslany(baker.make("bpp.Wydawnictwo_Ciagle"), uczelnia)
    assert public_url_for_sent(sent) == f"https://repo.example/items/{UUID}"


@pytest.mark.django_db
def test_repozytorium_bez_handle_pomija_zapisany_handle(bez_handle):
    from dspace_api.links import public_links_for_rec, public_url_for_sent

    rec = baker.make("bpp.Wydawnictwo_Ciagle")
    sent = _wyslany(rec, bez_handle, handle="123456789/5")
    url = f"https://repo.example/items/{UUID}"
    assert public_url_for_sent(sent) == url
    assert public_links_for_rec(rec) == [(bez_handle, url)]


@pytest.mark.django_db
def test_odpowiednik_bez_handle(bez_handle):
    from dspace_api.links import public_url_for_odpowiednik
    from dspace_api.models import Odpowiednik_DSpace

    rec = baker.make("bpp.Wydawnictwo_Ciagle")
    odp = Odpowiednik_DSpace.objects.create(
        content_type=ContentType.objects.get_for_model(rec),
        object_id=rec.pk,
        uczelnia=bez_handle,
        handle="123456789/5",
    )
    # sam handle — w repozytorium bez handle linku z niego nie ma
    assert public_url_for_odpowiednik(odp) is None
    odp.dspace_uuid = UUID
    assert public_url_for_odpowiednik(odp) == f"https://repo.example/items/{UUID}"


# --- Wysyłka -------------------------------------------------------------------


@pytest.mark.django_db
def test_wysylka_nie_zapisuje_handle(bez_handle):
    from dspace_api.eksport import eksportuj_rekord
    from dspace_api.models import SentToDSpace

    rec = _rekord_do_wysylki(bez_handle)
    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        client.create_item.return_value = (UUID, "123456789/5")
        (wynik,) = eksportuj_rekord(rec)
        client.fetch_handle.assert_not_called()

    assert wynik["status"] == "wyslano"
    assert wynik["url"] == f"https://repo.example/items/{UUID}"
    sent = SentToDSpace.objects.get_for_rec(rec, bez_handle)
    assert sent.dspace_handle == ""
    assert str(sent.dspace_uuid) == UUID


@pytest.mark.django_db
def test_aktualizacja_czysci_zapisany_handle(bez_handle):
    """Rekord wysłany, gdy repozytorium jeszcze „używało” handle — kolejna
    wysyłka nie doczytuje handle i usuwa zapisany."""
    from dspace_api.eksport import eksportuj_rekord
    from dspace_api.models import SentToDSpace

    rec = _rekord_do_wysylki(bez_handle)
    _wyslany(rec, bez_handle, handle="123456789/5")
    rec.tytul_oryginalny = "T2"
    rec.save()

    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        client.pobierz_item.return_value = {"metadata": {}}
        (wynik,) = eksportuj_rekord(rec)
        client.fetch_handle.assert_not_called()

    assert wynik["status"] == "zaktualizowano", wynik
    assert SentToDSpace.objects.get_for_rec(rec, bez_handle).dspace_handle == ""


@pytest.mark.django_db
def test_wysylka_z_handle_link_w_wyniku(uczelnia):
    from dspace_api.eksport import eksportuj_rekord

    rec = _rekord_do_wysylki(uczelnia)
    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        ClientCls.return_value.create_item.return_value = (UUID, "11089/5")
        (wynik,) = eksportuj_rekord(rec)
    assert wynik["url"] == "https://repo.example/handle/11089/5"


# --- Odpowiedniki --------------------------------------------------------------


@pytest.mark.django_db
def test_wyslany_bez_handle_nie_jest_szukany_ponownie(uczelnia):
    """Rekord wysłany z BPP (UUID, bez handle) ma już link — wyszukiwanie
    odpowiedników go pomija."""
    from dspace_api.odpowiedniki import _rekordy_do_sprawdzenia

    rec = baker.make("bpp.Wydawnictwo_Ciagle")
    _wyslany(rec, uczelnia)
    ct = ContentType.objects.get_for_model(rec)
    (qs,) = [qs for c, qs in _rekordy_do_sprawdzenia(uczelnia) if c == ct]
    assert not qs.filter(pk=rec.pk).exists()


@pytest.mark.django_db
def test_link_reczny_bez_handle(bez_handle):
    from dspace_api.links import rozpoznaj_link_do_repozytorium
    from dspace_api.odpowiedniki import ustaw_odpowiednik_reczny

    rec = baker.make("bpp.Wydawnictwo_Ciagle")
    url = "https://repo.example/handle/123456789/5"
    odp = ustaw_odpowiednik_reczny(rec, bez_handle, rozpoznaj_link_do_repozytorium(url))
    assert odp.handle == ""
    assert odp.url == url


@pytest.mark.django_db
def test_sam_handle_odrzucony_gdy_repozytorium_bez_handle(bez_handle):
    from dspace_api.admin_mixins import _clean_linku

    form = mock.Mock(cleaned_data={"pole": "123456789/5"})
    with pytest.raises(forms.ValidationError, match="nie używa handle"):
        _clean_linku("pole", bez_handle)(form)


@pytest.mark.django_db
def test_przeszukaj_nie_zapisuje_handle(bez_handle):
    from dspace_api.models import Dopasowanie_DSpace, Propozycja_Odpowiednika_DSpace
    from dspace_api.odpowiedniki import przeszukaj
    from dspace_api.wyszukiwanie import RekordDSpace

    baker.make("bpp.Wydawnictwo_Ciagle", tytul_oryginalny="X", rok=2020, doi="10.1/a")
    klient = mock.Mock()
    klient.szukaj_po_doi.return_value = [
        RekordDSpace(
            uuid=UUID,
            handle="123456789/5",
            url=f"https://repo.example/items/{UUID}",
            tytul="X",
            rok="2020",
            doi={"10.1/a"},
        )
    ]
    klient.szukaj_po_tytule.return_value = []
    d = Dopasowanie_DSpace.objects.create(uczelnia=bez_handle)
    przeszukaj(d, klient=klient, kierunek=Dopasowanie_DSpace.KIERUNEK.OD_BPP)

    p = Propozycja_Odpowiednika_DSpace.objects.get()
    assert p.handle == ""
    assert str(p.dspace_uuid) == UUID
