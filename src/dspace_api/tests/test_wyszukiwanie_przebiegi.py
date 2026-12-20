"""Wyszukiwanie odpowiedników w DSpace: jeden przebieg naraz na uczelnię
(z obsługą przebiegów zawieszonych) i opcja „od razu zastosuj pewne”."""

from datetime import timedelta
from unittest import mock

import pytest
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from django.utils import timezone
from model_bakery import baker

from dspace_api.models import (
    PEWNOSC,
    ZAWIESZONY_PO,
    Dopasowanie_DSpace,
    Odpowiednik_DSpace,
    Propozycja_Odpowiednika_DSpace,
)

API = "https://repo.example/server/api"
ADD = "admin:dspace_api_dopasowanie_dspace_add"
LISTA = "admin:dspace_api_dopasowanie_dspace_changelist"


@pytest.fixture
def uczelnia_dspace(settings):
    from cryptography.fernet import Fernet

    settings.DSPACE_CREDENTIALS_KEY = Fernet.generate_key().decode()
    u = baker.make("bpp.Uczelnia")
    u.dspace_api_endpoint = API
    u.save()
    return u


def _post(client, uczelnia, **dane):
    with mock.patch("dspace_api.admin.wyszukaj_odpowiedniki_w_dspace.delay") as delay:
        res = client.post(reverse(ADD), {"uczelnia": uczelnia.pk, **dane})
    return res, delay


def _postarz(d, o):
    Dopasowanie_DSpace.objects.filter(pk=d.pk).update(utworzono=timezone.now() - o)


# --- Jeden przebieg naraz ------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize(
    "status", [Dopasowanie_DSpace.STATUS.OCZEKUJE, Dopasowanie_DSpace.STATUS.TRWA]
)
def test_nie_mozna_uruchomic_gdy_trwa(status, admin_client, uczelnia_dspace):
    d = Dopasowanie_DSpace.objects.create(uczelnia=uczelnia_dspace, status=status)
    res, delay = _post(admin_client, uczelnia_dspace)
    tresc = res.content.decode()
    assert res.status_code == 200
    assert "trwa już wyszukiwanie" in tresc
    assert reverse("admin:dspace_api_dopasowanie_dspace_change", args=[d.pk]) in tresc
    assert "&lt;a href" not in tresc
    delay.assert_not_called()
    assert Dopasowanie_DSpace.objects.count() == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    "status", [Dopasowanie_DSpace.STATUS.ZAKONCZONE, Dopasowanie_DSpace.STATUS.BLAD]
)
def test_zakonczony_nie_blokuje(status, admin_client, uczelnia_dspace):
    Dopasowanie_DSpace.objects.create(uczelnia=uczelnia_dspace, status=status)
    res, delay = _post(admin_client, uczelnia_dspace)
    assert res.status_code == 302
    delay.assert_called_once()


@pytest.mark.django_db(transaction=True)
def test_inna_uczelnia_nie_blokuje(admin_client, uczelnia_dspace):
    inna = baker.make("bpp.Uczelnia")
    Dopasowanie_DSpace.objects.create(
        uczelnia=inna, status=Dopasowanie_DSpace.STATUS.TRWA
    )
    res, delay = _post(admin_client, uczelnia_dspace)
    assert res.status_code == 302
    delay.assert_called_once()


@pytest.mark.django_db(transaction=True)
def test_zawieszony_przebieg_nie_blokuje_i_jest_oznaczony(
    admin_client, uczelnia_dspace
):
    stary = Dopasowanie_DSpace.objects.create(
        uczelnia=uczelnia_dspace, status=Dopasowanie_DSpace.STATUS.TRWA
    )
    _postarz(stary, ZAWIESZONY_PO + timedelta(minutes=1))

    res, delay = _post(admin_client, uczelnia_dspace)
    assert res.status_code == 302
    delay.assert_called_once()
    stary.refresh_from_db()
    assert stary.status == Dopasowanie_DSpace.STATUS.BLAD
    assert "Przerwane" in stary.blad


@pytest.mark.django_db
def test_save_model_drugi_przebieg_w_wyscigu_nie_rusza(rf, admin_user, uczelnia_dspace):
    """Formularz przeszedł walidację, ale zanim zapisano, inny przebieg już
    wystartował (dwa kliknięcia) — drugi zostaje zapisany jako błąd."""
    from django.contrib import admin as dj_admin
    from django.contrib.messages.storage.fallback import FallbackStorage

    model_admin = dj_admin.site._registry[Dopasowanie_DSpace]
    Dopasowanie_DSpace.objects.create(
        uczelnia=uczelnia_dspace, status=Dopasowanie_DSpace.STATUS.OCZEKUJE
    )
    request = rf.post("/")
    request.user = admin_user
    request.session = {}
    request._messages = FallbackStorage(request)
    obj = Dopasowanie_DSpace(uczelnia=uczelnia_dspace)
    form = mock.Mock(cleaned_data={"adres_repozytorium": API})
    with mock.patch("dspace_api.admin.wyszukaj_odpowiedniki_w_dspace.delay") as d:
        model_admin.save_model(request, obj, form, False)
    d.assert_not_called()
    obj.refresh_from_db()
    assert obj.status == Dopasowanie_DSpace.STATUS.BLAD
    assert "Nie uruchomiono" in obj.blad


@pytest.mark.django_db
def test_zadanie_pomija_przebieg_nie_oczekujacy(uczelnia_dspace):
    from dspace_api.tasks import wyszukaj_odpowiedniki_w_dspace

    d = Dopasowanie_DSpace.objects.create(
        uczelnia=uczelnia_dspace, status=Dopasowanie_DSpace.STATUS.TRWA
    )
    with mock.patch("dspace_api.odpowiedniki.przeszukaj") as przeszukaj:
        wyszukaj_odpowiedniki_w_dspace(d.pk)
    przeszukaj.assert_not_called()


@pytest.mark.django_db
def test_lista_pokazuje_trwajace(admin_client, uczelnia_dspace):
    Dopasowanie_DSpace.objects.create(
        uczelnia=uczelnia_dspace, status=Dopasowanie_DSpace.STATUS.TRWA
    )
    tresc = admin_client.get(reverse(LISTA)).content.decode()
    assert "trwa wyszukiwanie z" in tresc
    assert "poczekaj na koniec" in tresc


@pytest.mark.django_db
def test_lista_bez_komunikatu_gdy_nic_nie_trwa(admin_client, uczelnia_dspace):
    tresc = admin_client.get(reverse(LISTA)).content.decode()
    assert "poczekaj na koniec" not in tresc


# --- Od razu zastosuj pewne ----------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_formularz_zapisuje_opcje_zastosuj_pewne(admin_client, uczelnia_dspace):
    res = admin_client.get(reverse(ADD))
    assert "Od razu zastosuj pewne dopasowania" in res.content.decode()
    res, _d = _post(admin_client, uczelnia_dspace, zastosuj_pewne_od_razu="on")
    assert res.status_code == 302
    assert Dopasowanie_DSpace.objects.get().zastosuj_pewne_od_razu is True


def _rekord_z_doi(doi):
    return baker.make(
        "bpp.Wydawnictwo_Ciagle", tytul_oryginalny=f"Praca {doi}", rok=2020, doi=doi
    )


def _item(uuid, handle, tytul, doi):
    return {
        "_embedded": {
            "indexableObject": {
                "uuid": uuid,
                "handle": handle,
                "name": tytul,
                "metadata": {
                    "dc.title": [{"value": tytul}],
                    "dc.date.issued": [{"value": "2020"}],
                    "dc.identifier.doi": [{"value": doi}],
                },
            }
        }
    }


class _Klient:
    """Atrapa klienta: rekord „10.1/a” pewny po DOI, reszta bez wyników."""

    def __init__(self):
        from dspace_api.wyszukiwanie import PublicznyKlientDSpace

        self._parser = PublicznyKlientDSpace(API)

    def _odp(self, items):
        return self._parser._parsuj(
            {"_embedded": {"searchResult": {"_embedded": {"objects": items}}}}
        )

    def szukaj_po_doi(self, doi):
        if doi == "10.1/a":
            return self._odp(
                [_item("11111111-1111-1111-1111-111111111111", "1/a", "X", doi)]
            )
        return []

    def szukaj_po_tytule(self, tytul):
        return []


@pytest.mark.django_db
@pytest.mark.parametrize("wlaczone", [True, False])
def test_przeszukaj_od_razu_stosuje_pewne(wlaczone, uczelnia_dspace):
    from dspace_api.odpowiedniki import przeszukaj

    rec = _rekord_z_doi("10.1/a")
    d = Dopasowanie_DSpace.objects.create(
        uczelnia=uczelnia_dspace, zastosuj_pewne_od_razu=wlaczone
    )
    przeszukaj(d, klient=_Klient(), kierunek=Dopasowanie_DSpace.KIERUNEK.OD_BPP)
    d.refresh_from_db()
    assert d.status == Dopasowanie_DSpace.STATUS.ZAKONCZONE
    p = Propozycja_Odpowiednika_DSpace.objects.get()
    assert p.pewnosc == PEWNOSC.PEWNE
    if wlaczone:
        assert d.zastosowano_pewnych == 1
        assert p.decyzja == Propozycja_Odpowiednika_DSpace.DECYZJA.ZASTOSOWANO
        assert Odpowiednik_DSpace.objects.get().object_id == rec.pk
    else:
        assert d.zastosowano_pewnych == 0
        assert p.decyzja == Propozycja_Odpowiednika_DSpace.DECYZJA.CZEKA
        assert not Odpowiednik_DSpace.objects.exists()


@pytest.mark.django_db
def test_zastosuj_pewne_nie_nadpisuje_powiazan_dodanych_w_trakcie(uczelnia_dspace):
    from dspace_api.models import SPOSOB_DOPASOWANIA
    from dspace_api.odpowiedniki import zastosuj_pewne

    rec = _rekord_z_doi("10.1/a")
    d = Dopasowanie_DSpace.objects.create(uczelnia=uczelnia_dspace)
    Propozycja_Odpowiednika_DSpace.objects.create(
        dopasowanie=d,
        content_type=ContentType.objects.get_for_model(rec),
        object_id=rec.pk,
        handle="1/a",
        pewnosc=PEWNOSC.PEWNE,
    )
    Odpowiednik_DSpace.objects.create(
        rekord=rec, uczelnia=uczelnia_dspace, handle="9/reczny"
    )
    assert zastosuj_pewne(d, nie_nadpisuj=True) == 0
    odp = Odpowiednik_DSpace.objects.get()
    assert odp.handle == "9/reczny"
    assert odp.sposob == SPOSOB_DOPASOWANIA.RECZNIE


@pytest.mark.django_db
def test_lista_pokazuje_opcje_i_liczbe_zastosowanych(admin_client, uczelnia_dspace):
    Dopasowanie_DSpace.objects.create(
        uczelnia=uczelnia_dspace,
        status=Dopasowanie_DSpace.STATUS.ZAKONCZONE,
        zastosuj_pewne_od_razu=True,
        zastosowano_pewnych=7,
    )
    tresc = admin_client.get(reverse(LISTA)).content.decode()
    assert "Pewne od razu" in tresc
    assert "tak — zastosowano 7" in tresc
