"""
Publication and navigation autocomplete tests.

This module contains tests for:
- Navigation autocomplete (admin and global)
- PBN Publication autocomplete
- PBN Journal autocomplete
- Konferencja (conference) autocomplete
"""

import pytest
from django.urls import reverse
from model_bakery import baker
from pbn_client.const import PBN_GET_JOURNAL_BY_ID

from bpp.const import PBN_UID_LEN
from bpp.models.konferencja import Konferencja
from bpp.views.autocomplete import (
    AdminNavigationAutocomplete,
    GlobalNavigationAutocomplete,
)
from bpp.views.autocomplete.pbn_api import (
    JournalAutocomplete,
    PublicationAutocomplete,
    PublisherPBNAutocomplete,
)
from fixtures.pbn_api import (
    pbn_journal_json,
    pbn_pageable_json,
    pbn_publication_json,
    pbn_publisher_json,
)
from pbn_api.client import PBN_GET_PUBLICATION_BY_ID_URL, PBN_SEARCH_PUBLICATIONS_URL
from pbn_api.models import Journal, Publication, Publisher


@pytest.mark.django_db
def test_admin_konferencje(rf, admin_user):
    """Upewnij sie, ze konferencje wyskakuja w AdminAutoComplete."""
    k = baker.make(Konferencja, nazwa="test 54")
    a = AdminNavigationAutocomplete()
    a.request = rf.get("/")
    a.request.user = admin_user
    a.q = "test 54"
    assert k in a.get_queryset()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "klass", [AdminNavigationAutocomplete, GlobalNavigationAutocomplete]
)
def test_NavigationAutocomplete_no_queries(
    django_assert_max_num_queries,
    klass,
    jednostka,
    zrodlo,
    wydawnictwo_ciagle,
    wydawnictwo_zwarte,
    autor_jan_kowalski,
    autor_jan_nowak,
    rf,
    admin_user,
):
    """Test that navigation autocomplete uses a reasonable number of queries."""
    req = rf.get("/", data={"q": "Je"})
    req.user = admin_user
    with django_assert_max_num_queries(16):
        a = klass()
        a.request = req
        a.q = "Je"  # literka
        a.get(req)

    with django_assert_max_num_queries(16):
        a = klass()
        a.q = "T" * 24  # PBN UID
        a.request = req
        a.get(req)

    with django_assert_max_num_queries(16):
        a = klass()
        a.request = req
        a.q = "T" * 19  # orcid
        a.get(req)


@pytest.mark.django_db
def test_PublicationAutocomplete_get_create_option(rf, admin_user):
    """Test PBN Publication autocomplete create option for UID."""
    ac = PublicationAutocomplete()
    ac.request = rf.get("/")
    ac.request.user = admin_user
    ac.q = "1" * PBN_UID_LEN
    res = ac.get_create_option({"object_list": []}, "1" * PBN_UID_LEN)
    assert str(res[0]["text"]).find("Pobierz rekord o UID") >= 0


@pytest.mark.django_db
def test_PublicationAutocomplete_get_queryset():
    """Test PBN Publication autocomplete queryset by UID and title."""
    ac = PublicationAutocomplete()

    baker.make(
        Publication,
        pk="1" * PBN_UID_LEN,
        **pbn_publication_json(2020, title="Takie tam"),
    )

    ac.q = "1" * PBN_UID_LEN
    assert ac.get_queryset().exists()
    ac.q = "Takie tam"
    assert ac.get_queryset().exists()


@pytest.mark.django_db
def test_JournalAutocomplete_get_queryset():
    """Test PBN Journal autocomplete queryset by UID and title."""
    ac = JournalAutocomplete()

    baker.make(
        Journal,
        pk="1" * PBN_UID_LEN,
        **pbn_journal_json(title="Test"),
    )

    ac.q = "1" * PBN_UID_LEN
    assert ac.get_queryset().exists()
    ac.q = "Test"
    assert ac.get_queryset().exists()


@pytest.mark.django_db
def test_PublicationAutocomplete_create_object(
    pbn_uczelnia, pbn_client, rf, admin_user, pbn_serwer
):
    """Test PBN Publication autocomplete object creation from PBN API."""
    ac = PublicationAutocomplete()
    ac.request = rf.get("/")
    ac.request.user = admin_user

    ROK = 2020
    UID_REKORDU = "1" * PBN_UID_LEN
    ISBN = "123-123-123-123"

    pub1 = pbn_publication_json(ROK, mongoId=UID_REKORDU, isbn=ISBN)
    pbn_serwer.expect_request(PBN_SEARCH_PUBLICATIONS_URL).respond_with_json(
        pbn_pageable_json([pub1])
    )
    pbn_serwer.expect_request(
        PBN_GET_PUBLICATION_BY_ID_URL.format(id=UID_REKORDU)
    ).respond_with_json(pub1)

    assert ac.create_object(UID_REKORDU)


@pytest.mark.django_db
def test_PublicationAutocomplete_post(
    pbn_uczelnia, pbn_client, rf, admin_user, pbn_serwer
):
    """Test PBN Publication autocomplete POST request handling."""
    ac = PublicationAutocomplete()

    ROK = 2020
    UID_REKORDU = "1" * PBN_UID_LEN
    ISBN = "123-123-123-123"

    pub1 = pbn_publication_json(ROK, mongoId=UID_REKORDU, isbn=ISBN)
    pbn_serwer.expect_request(PBN_SEARCH_PUBLICATIONS_URL).respond_with_json(
        pbn_pageable_json([pub1])
    )
    pbn_serwer.expect_request(
        PBN_GET_PUBLICATION_BY_ID_URL.format(id=UID_REKORDU)
    ).respond_with_json(pub1)

    ac.request = rf.post("/", data={"text": UID_REKORDU})
    ac.request.user = admin_user
    assert ac.create_object(UID_REKORDU)


@pytest.mark.django_db
def test_JournalAutocomplete_post(pbn_uczelnia, pbn_client, rf, admin_user, pbn_serwer):
    """Test PBN Journal autocomplete POST request handling."""
    ac = JournalAutocomplete()

    UID_REKORDU = "1" * PBN_UID_LEN
    ISSN = "4567-4567"

    pub1 = pbn_journal_json(mongoId=UID_REKORDU, issn=ISSN)
    pbn_serwer.expect_request(
        PBN_GET_JOURNAL_BY_ID.format(id=UID_REKORDU)
    ).respond_with_json(pub1)

    ac.request = rf.post("/", data={"text": UID_REKORDU})
    ac.request.user = admin_user
    assert ac.create_object(UID_REKORDU)


@pytest.mark.django_db
def test_PublisherPBNAutocomplete_get_create_option_staff(rf, admin_user):
    """Test PBN Publisher autocomplete create option for UID - staff user."""
    ac = PublisherPBNAutocomplete()
    ac.request = rf.get("/")
    ac.request.user = admin_user
    ac.q = "1" * PBN_UID_LEN
    res = ac.get_create_option({"object_list": []}, "1" * PBN_UID_LEN)
    assert str(res[0]["text"]).find("Pobierz rekord o UID") >= 0


@pytest.mark.django_db
def test_PublisherPBNAutocomplete_get_create_option_non_staff(rf, normal_django_user):
    """Test PBN Publisher autocomplete create option for UID - non-staff user."""
    ac = PublisherPBNAutocomplete()
    ac.request = rf.get("/")
    ac.request.user = normal_django_user
    ac.q = "1" * PBN_UID_LEN
    # Non-staff user should not see the create option
    res = ac.get_create_option({"object_list": []}, "1" * PBN_UID_LEN)
    assert len(res) == 0


@pytest.mark.django_db
def test_PublisherPBNAutocomplete_has_add_permission_staff(rf, admin_user):
    """Test PBN Publisher autocomplete - staff has add permission."""
    ac = PublisherPBNAutocomplete()
    request = rf.get("/")
    request.user = admin_user
    assert ac.has_add_permission(request) is True


@pytest.mark.django_db
def test_PublisherPBNAutocomplete_has_add_permission_non_staff(rf, normal_django_user):
    """Test PBN Publisher autocomplete - non-staff denied add permission."""
    ac = PublisherPBNAutocomplete()
    request = rf.get("/")
    request.user = normal_django_user
    assert ac.has_add_permission(request) is False


@pytest.mark.django_db
def test_PublisherPBNAutocomplete_get_queryset():
    """Test PBN Publisher autocomplete queryset by UID and name."""
    ac = PublisherPBNAutocomplete()

    baker.make(
        Publisher,
        pk="1" * PBN_UID_LEN,
        **pbn_publisher_json(publisherName="Test Publisher"),
    )

    ac.q = "1" * PBN_UID_LEN
    assert ac.get_queryset().exists()
    ac.q = "Test Publisher"
    assert ac.get_queryset().exists()


@pytest.mark.django_db
def test_PublisherPBNAutocomplete_post(
    pbn_uczelnia, pbn_client, rf, admin_user, pbn_serwer
):
    """Test PBN Publisher autocomplete POST request handling."""
    ac = PublisherPBNAutocomplete()

    UID_REKORDU = "1" * PBN_UID_LEN
    MNISW_ID = 12345

    pub1 = pbn_publisher_json(mongoId=UID_REKORDU, mniswId=MNISW_ID)
    pbn_serwer.expect_request(f"/api/v1/publishers/{UID_REKORDU}").respond_with_json(
        pub1
    )

    ac.request = rf.post("/", data={"text": UID_REKORDU})
    ac.request.user = admin_user
    assert ac.create_object(UID_REKORDU)


# --- „Adminowe” autocomplete prac ciągłych i zwartych: dostęp ------------

ADMIN_AUTOCOMPLETE_PRAC = [
    ("bpp:wydawnictwo-ciagle-admin-autocomplete", "Wydawnictwo_Ciagle"),
    ("bpp:wydawnictwo-zwarte-admin-autocomplete", "Wydawnictwo_Zwarte"),
]


@pytest.fixture
def status_ukryty_w_podgladzie(uczelnia):
    from bpp.models import Status_Korekty, Ukryj_Status_Korekty

    status = baker.make(Status_Korekty, nazwa="tajny-status")
    Ukryj_Status_Korekty.objects.create(
        uczelnia=uczelnia,
        status_korekty=status,
        multiwyszukiwarka=False,
        podglad=True,
        raporty=False,
        rankingi=False,
        sloty=False,
        api=False,
        cerif=False,
    )
    return status


@pytest.mark.django_db
@pytest.mark.parametrize("url,model", ADMIN_AUTOCOMPLETE_PRAC)
def test_admin_autocomplete_prac_anonim_bez_dostepu(client, url, model):
    baker.make(f"bpp.{model}", tytul_oryginalny="Tajnyrekord")
    res = client.get(reverse(url), {"q": "Tajny"})
    assert res.status_code in (302, 403)
    assert b"Tajnyrekord" not in res.content


@pytest.mark.django_db
@pytest.mark.parametrize("url,model", ADMIN_AUTOCOMPLETE_PRAC)
def test_admin_autocomplete_prac_zalogowany_bez_grupy_bez_dostepu(
    client, normal_django_user, url, model
):
    baker.make(f"bpp.{model}", tytul_oryginalny="Tajnyrekord")
    client.force_login(normal_django_user)
    res = client.get(reverse(url), {"q": "Tajny"})
    assert res.status_code in (302, 403)
    assert b"Tajnyrekord" not in res.content


@pytest.mark.django_db
@pytest.mark.parametrize("url,model", ADMIN_AUTOCOMPLETE_PRAC)
def test_admin_autocomplete_prac_redaktor_widzi_rekord(
    client, wprowadzanie_danych_user, status_ukryty_w_podgladzie, url, model
):
    baker.make(
        f"bpp.{model}",
        tytul_oryginalny="Tajnyrekord",
        status_korekty=status_ukryty_w_podgladzie,
    )
    client.force_login(wprowadzanie_danych_user)
    res = client.get(reverse(url), {"q": "Tajny"})
    assert res.status_code == 200
    assert b"Tajnyrekord" in res.content


@pytest.mark.django_db
@pytest.mark.parametrize(
    "widok",
    ["Wydawnictwo_CiagleAdminAutocomplete", "Wydawnictwo_ZwarteAdminAutocomplete"],
)
def test_admin_autocomplete_prac_queryset_bez_ukrytych_statusow(
    rf, status_ukryty_w_podgladzie, widok
):
    """Druga linia obrony: queryset sam pomija ukryte statusy, gdy oglądający
    nie ma uprawnień redaktorskich."""
    from django.contrib.auth.models import AnonymousUser

    from bpp.views import autocomplete

    klasa = getattr(autocomplete, widok)
    model = klasa.__name__.replace("AdminAutocomplete", "")
    ukryty = baker.make(
        f"bpp.{model}",
        tytul_oryginalny="Tajnyrekord",
        status_korekty=status_ukryty_w_podgladzie,
    )
    jawny = baker.make(f"bpp.{model}", tytul_oryginalny="Tajnyjawny")

    request = rf.get("/")
    request.user = AnonymousUser()
    view = klasa()
    view.request = request
    view.q = "Tajny"
    pks = set(view.get_queryset().values_list("pk", flat=True))
    assert jawny.pk in pks
    assert ukryty.pk not in pks
