"""FD 716: dopasowanie do autora, który ma już inny profil PBN.

Importer dopasowuje naukowców PBN do autorów BPP po imieniu i nazwisku.
Gdy znaleziony autor jest już powiązany z INNYM profilem PBN (np. w PBN
powstał zdublowany profil tej samej osoby), powiązanie jest niemożliwe.
Wcześniej importer pokazywał takie dopasowanie jak każde inne (zielony
przycisk „Powiąż”, liczone w „Powiąż wszystkich”), a po kliknięciu
zwracał angielski komunikat „Autor already linked to different PBN UID”.
"""

import json
from pathlib import Path

import pytest
from django.urls import reverse
from model_bakery import baker

import importer_autorow_pbn
from bpp.models import Autor
from importer_autorow_pbn.models import CachedScientistMatch
from pbn_api.models import Scientist

STARY_UID = "5ebff12ead49b31ccebe1334"
NOWY_UID = "6ae16c39c214ec314b0e64cc"


@pytest.fixture
def konflikt(create_scientist):
    """Nowy profil PBN dopasowany do autora powiązanego ze starym profilem."""
    stary = baker.make(Scientist, mongoId=STARY_UID, from_institution_api=False)
    autor = baker.make(Autor, nazwisko="Serwa", imiona="Marta", pbn_uid=stary)
    nowy = create_scientist(NOWY_UID, lastName="Serwa", name="Marta")
    CachedScientistMatch.objects.filter(scientist=nowy).update(matched_autor=autor)
    return nowy, autor


@pytest.fixture
def zwykle_dopasowanie(create_scientist):
    """Naukowiec PBN dopasowany do autora bez profilu PBN — da się powiązać."""
    autor = baker.make(Autor, nazwisko="Kowalski", imiona="Jan", pbn_uid=None)
    naukowiec = create_scientist("6a0000000000000000000001", "Kowalski", "Jan")
    CachedScientistMatch.objects.filter(scientist=naukowiec).update(matched_autor=autor)
    return naukowiec, autor


@pytest.mark.django_db
def test_lista_oznacza_konflikt_zamiast_przycisku_powiaz(
    client, admin_user, konflikt, zwykle_dopasowanie
):
    client.force_login(admin_user)
    res = client.get(reverse("importer_autorow_pbn:main"))
    tresc = res.content.decode()

    # Konflikt: ostrzeżenie ze starym UID, bez przycisku „Powiąż” dla niego
    assert "ma już przypisany inny profil PBN" in tresc
    assert STARY_UID in tresc
    # tylko zwykłe dopasowanie ma przycisk „Powiąż”
    assert tresc.count('class="button tiny success link-to-existing"') == 1

    # Statystyki i akcje masowe nie liczą konfliktu jako dopasowania
    assert res.context["total_with_matches"] == 1
    assert res.context["total_konflikty"] == 1
    assert res.context["total_bez_dopasowania"] == 0
    assert "Powiąż wszystkich z dopasowaniem (1)" in tresc


@pytest.mark.django_db
def test_powiaz_konflikt_komunikat_po_polsku(client, admin_user, konflikt):
    nowy, autor = konflikt
    client.force_login(admin_user)
    res = client.post(
        reverse("importer_autorow_pbn:link_scientist", args=[nowy.pk]),
        {"autor_id": str(autor.pk)},
    )
    data = json.loads(res.content)
    assert data["status"] == "error"
    assert "already linked" not in data["message"]
    assert "inny profil PBN" in data["message"]
    assert STARY_UID in data["message"]
    autor.refresh_from_db()
    assert autor.pbn_uid_id == STARY_UID


@pytest.mark.django_db
def test_powiaz_wszystkich_pomija_konflikt_z_opisem(
    client, admin_user, konflikt, zwykle_dopasowanie
):
    _, autor = konflikt
    naukowiec, zwykly_autor = zwykle_dopasowanie
    client.force_login(admin_user)
    res = client.post(reverse("importer_autorow_pbn:link_all_scientists"))
    data = json.loads(res.content)

    assert data["linked_count"] == 1
    assert len(data["errors"]) == 1
    assert STARY_UID in data["errors"][0]
    assert "inny profil PBN" in data["errors"][0]

    autor.refresh_from_db()
    zwykly_autor.refresh_from_db()
    assert autor.pbn_uid_id == STARY_UID
    assert zwykly_autor.pbn_uid_id == naukowiec.pk


@pytest.mark.django_db
def test_powiaz_wszystkich_pomija_dwa_profile_do_jednego_autora(
    client, admin_user, create_scientist
):
    """Dwa niepowiązane profile PBN dopasowane do jednego autora bez profilu.

    Wcześniej „Powiąż wszystkich” wiązało oba po kolei i autor po cichu
    kończył z profilem, który przyszedł ostatni.
    """
    autor = baker.make(Autor, nazwisko="Serwa", imiona="Marta", pbn_uid=None)
    stary = create_scientist(STARY_UID, lastName="Serwa", name="Marta")
    nowy = create_scientist(NOWY_UID, lastName="Serwa", name="Marta")
    CachedScientistMatch.objects.filter(scientist__in=[stary, nowy]).update(
        matched_autor=autor
    )
    client.force_login(admin_user)

    # Liczniki na liście nie zapowiadają powiązania, którego nie będzie
    lista = client.get(reverse("importer_autorow_pbn:main"))
    assert lista.context["total_with_matches"] == 0
    assert lista.context["total_wiele_profili"] == 2
    assert lista.context["total_bez_dopasowania"] == 0

    res = client.post(reverse("importer_autorow_pbn:link_all_scientists"))
    data = json.loads(res.content)

    assert data["linked_count"] == 0
    assert len(data["errors"]) == 1
    assert "kilka profili PBN" in data["errors"][0]
    assert STARY_UID in data["errors"][0] and NOWY_UID in data["errors"][0]
    autor.refresh_from_db()
    assert autor.pbn_uid_id is None


@pytest.mark.django_db
def test_akcje_zbiorcze_respektuja_wyszukiwanie(
    client, admin_user, konflikt, zwykle_dopasowanie, create_scientist
):
    """Akcje zbiorcze działają na tej samej liście, którą widać na stronie.

    Wcześniej żądanie szło bez ``q``/``pokaz_wszystkich`` i obejmowało
    wszystkich naukowców, mimo że okienko pokazywało liczbę z wyszukiwania.
    """
    inny_autor = baker.make(Autor, nazwisko="Nowak", imiona="Anna", pbn_uid=None)
    inny = create_scientist("6a0000000000000000000002", "Nowak", "Anna")
    CachedScientistMatch.objects.filter(scientist=inny).update(matched_autor=inny_autor)
    _, kowalski = zwykle_dopasowanie
    client.force_login(admin_user)

    lista = client.get(reverse("importer_autorow_pbn:main") + "?q=Kowalski")
    tresc = lista.content.decode()
    # Skrypt w pliku (CSP bez 'unsafe-inline') dokleja bieżące wyszukiwanie.
    assert "importer_autorow_pbn/js/importer" in tresc
    skrypt = (
        Path(importer_autorow_pbn.__file__).parent
        / "static/importer_autorow_pbn/js/importer.js"
    ).read_text(encoding="utf-8")
    assert "+ window.location.search" in skrypt
    assert lista.context["total_with_matches"] == 1

    url = reverse("importer_autorow_pbn:link_all_scientists") + "?q=Kowalski"
    data = json.loads(client.post(url).content)
    assert data["linked_count"] == 1

    kowalski.refresh_from_db()
    inny_autor.refresh_from_db()
    assert kowalski.pbn_uid_id == "6a0000000000000000000001"
    assert inny_autor.pbn_uid_id is None

    url = reverse("importer_autorow_pbn:create_all_unmatched") + "?q=Kowalski"
    data = json.loads(client.post(url).content)
    assert data.get("created_count", 0) == 0
