import pytest
from django.urls import reverse
from playwright.sync_api import Page, expect

from django_bpp.playwright_util import przejdz_do_zakladki
from fixtures.pbn_api import pbn_pageable_json, pbn_publication_json
from pbn_api.client import PBN_GET_PUBLICATION_BY_ID_URL, PBN_SEARCH_PUBLICATIONS_URL
from pbn_api.models import Publication
from pbn_api.models.publication import STATUS_ACTIVE


def przejdz_do_identyfikatorow(admin_page: Page):
    """DOI jest w zakładce „Identyfikatory i linki”; tytuł, rok i ISBN —
    w „Opisie”."""
    przejdz_do_zakladki(admin_page, "identyfikatory-i-linki")


def przejdz_do_odpowiednika_pbn(admin_page: Page):
    """„Odpowiednik w PBN” i przycisk „Pobierz z PBN” to pierwsze pole
    zakładki „Punktacja i ewaluacja”."""
    przejdz_do_zakladki(admin_page, "punktacja-i-ewaluacja")


def potwierdz_odpowiednik_po_doi(admin_page: Page, wydawnictwo):
    """Wydawnictwo ciągłe to artykuł — rekord PBN typu ARTICLE znaleziony po
    DOI trafia do pola od razu, a komunikat pojawia się przy przycisku (bez
    alert()). W nowym wydawnictwie zwartym rodzaj rekordu (książka /
    rozdział) nie jest jeszcze ustalony, więc BPP niczego nie wstawia samo —
    redaktor wybiera rekord z listy."""
    komunikat = admin_page.locator("#id_pobierz_z_pbn_komunikat")
    if wydawnictwo == "wydawnictwo_ciagle":
        expect(komunikat).to_contain_text("Znaleziono po: DOI")
    else:
        expect(komunikat).to_contain_text("wybierz właściwy")
        # Podpowiedź, co zrobić, żeby BPP wstawiło rekord samo.
        expect(admin_page.locator("#id_pobierz_z_pbn_podpowiedz")).to_contain_text(
            "Charakter formalny"
        )
        admin_page.locator(".pobierz-z-pbn-wybierz").first.click()


@pytest.mark.serial
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("wydawnictwo", ["wydawnictwo_ciagle", "wydawnictwo_zwarte"])
def test_change_form_get_pbn_by_doi_via_api_nie_ma_w_api_jest_w_bazie(
    admin_page: Page, channels_live_server, wydawnictwo, pbn_serwer
):
    """Test PBN DOI lookup finds record in local database when not in API."""
    url = reverse(f"admin:bpp_{wydawnictwo}_add")
    admin_page.goto(channels_live_server.url + url)
    admin_page.wait_for_load_state("domcontentloaded")

    ROK = "2222"
    DOI = "123"
    UID_REKORDU = "aosidjfoasidjfasdfghjksl"

    try:
        res = Publication.objects.create(
            mongoId=UID_REKORDU,
            verificationLevel="moze",
            verified=True,
            status="ACTIVE",
            versions=[
                {
                    "current": True,
                    "object": {
                        "year": ROK,
                        "doi": DOI,
                        "title": "Ten tego",
                        "type": "ARTICLE",
                    },
                }
            ],
        )
        pbn_serwer.expect_request(PBN_SEARCH_PUBLICATIONS_URL).respond_with_json(
            pbn_pageable_json([])
        )

        admin_page.fill("#id_tytul_oryginalny", "nie istotny")
        admin_page.fill("#id_rok", ROK)
        przejdz_do_identyfikatorow(admin_page)
        admin_page.fill("#id_doi", DOI)
        przejdz_do_odpowiednika_pbn(admin_page)

        # FD#515: jeden przycisk, bez wyboru „po czym”.
        admin_page.wait_for_selector("#id_pobierz_z_pbn", state="visible")
        admin_page.locator("#id_pobierz_z_pbn").click()

        potwierdz_odpowiednik_po_doi(admin_page, wydawnictwo)
        # Verify pbn_uid field was populated with the local database record
        expect(admin_page.locator("#id_pbn_uid")).to_have_value(UID_REKORDU)
        expect(admin_page.locator("#id_pobierz_z_pbn")).to_be_hidden()
    finally:
        res.delete()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("wydawnictwo", ["wydawnictwo_ciagle", "wydawnictwo_zwarte"])
def test_change_form_get_pbn_by_doi_via_api_jest_w_api(
    admin_page: Page, channels_live_server, wydawnictwo, pbn_serwer
):
    """Test PBN DOI lookup finds record via API."""
    url = reverse(f"admin:bpp_{wydawnictwo}_add")
    admin_page.goto(channels_live_server.url + url)
    admin_page.wait_for_load_state("domcontentloaded")

    ROK = "2222"
    DOI = "123"
    UID_REKORDU = "aosidjfoasidjfasdfghjksl"

    # Setup mock PBN API responses
    pub1 = pbn_publication_json(ROK, mongoId=UID_REKORDU, doi=DOI)
    pub1["versions"][0]["object"]["type"] = "ARTICLE"
    pbn_serwer.expect_request(PBN_SEARCH_PUBLICATIONS_URL).respond_with_json(
        pbn_pageable_json([pub1])
    )
    pbn_serwer.expect_request(
        PBN_GET_PUBLICATION_BY_ID_URL.format(id=UID_REKORDU)
    ).respond_with_json(pub1)

    admin_page.fill("#id_tytul_oryginalny", "nie istotny")
    admin_page.fill("#id_rok", ROK)
    przejdz_do_identyfikatorow(admin_page)
    admin_page.fill("#id_doi", DOI)
    przejdz_do_odpowiednika_pbn(admin_page)

    # FD#515: jeden przycisk, bez wyboru „po czym”.
    admin_page.wait_for_selector("#id_pobierz_z_pbn", state="visible")
    admin_page.locator("#id_pobierz_z_pbn").click()

    potwierdz_odpowiednik_po_doi(admin_page, wydawnictwo)
    # Verify pbn_uid field was populated with the API result
    expect(admin_page.locator("#id_pbn_uid")).to_have_value(UID_REKORDU)
    expect(admin_page.locator("#id_pobierz_z_pbn")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("field_name", ["isbn", "e_isbn"])
def test_change_form_get_pbn_by_isbn_or_eisbn_via_api_pub_jest_w_api(
    admin_page: Page, channels_live_server, field_name, pbn_serwer
):
    """Test PBN ISBN/eISBN lookup finds record via API."""
    url = reverse("admin:bpp_wydawnictwo_zwarte_add")
    admin_page.goto(channels_live_server.url + url)
    admin_page.wait_for_load_state("domcontentloaded")

    ROK = "2222"
    ISBN = "123"
    UID_REKORDU = "aosidjfoasidjfasdfghjksl"

    # Setup mock PBN API responses
    pub1 = pbn_publication_json(ROK, mongoId=UID_REKORDU, isbn=ISBN)
    pbn_serwer.expect_request(PBN_SEARCH_PUBLICATIONS_URL).respond_with_json(
        pbn_pageable_json([pub1])
    )
    pbn_serwer.expect_request(
        PBN_GET_PUBLICATION_BY_ID_URL.format(id=UID_REKORDU)
    ).respond_with_json(pub1)

    admin_page.fill("#id_tytul_oryginalny", "nie istotny")
    admin_page.fill("#id_rok", ROK)
    admin_page.fill(f"#id_{field_name}", ISBN)
    przejdz_do_odpowiednika_pbn(admin_page)

    # FD#515: jeden przycisk, bez wyboru „po czym”.
    admin_page.wait_for_selector("#id_pobierz_z_pbn", state="visible")
    admin_page.locator("#id_pobierz_z_pbn").click()

    # Sam ISBN przy innym tytule nie wystarcza do wstawienia bez
    # pytania — redaktor wybiera rekord z listy przy przycisku.
    expect(admin_page.locator("#id_pobierz_z_pbn_komunikat")).to_contain_text(
        "wybierz właściwy"
    )
    admin_page.locator(".pobierz-z-pbn-wybierz").first.click()
    # Verify pbn_uid field was populated with the API result
    expect(admin_page.locator("#id_pbn_uid")).to_have_value(UID_REKORDU)
    expect(admin_page.locator("#id_pobierz_z_pbn")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("field_name", ["isbn", "e_isbn"])
def test_change_form_get_pbn_by_isbn_or_eisbn_via_api_pub_jest_w_lokalnej_bazie(
    admin_page: Page, channels_live_server, field_name, pbn_serwer
):
    """Test PBN ISBN/eISBN lookup finds record in local database when not in API."""
    url = reverse("admin:bpp_wydawnictwo_zwarte_add")
    admin_page.goto(channels_live_server.url + url)
    admin_page.wait_for_load_state("domcontentloaded")

    ROK = "2222"
    ISBN = "123"
    UID_REKORDU = "aosidjfoasidjfasdfghjksl"

    try:
        pub = Publication.objects.create(
            mongoId=UID_REKORDU,
            verificationLevel="moze",
            verified=True,
            status=STATUS_ACTIVE,
            versions=[
                {
                    "current": True,
                    "object": {"year": ROK, "isbn": ISBN, "title": "Ten tego"},
                }
            ],
        )

        pbn_serwer.expect_request(PBN_SEARCH_PUBLICATIONS_URL).respond_with_json(
            pbn_pageable_json([])
        )

        admin_page.fill("#id_tytul_oryginalny", "nie istotny")
        admin_page.fill("#id_rok", ROK)
        admin_page.fill(f"#id_{field_name}", ISBN)
        przejdz_do_odpowiednika_pbn(admin_page)

        # FD#515: jeden przycisk, bez wyboru „po czym”.
        admin_page.wait_for_selector("#id_pobierz_z_pbn", state="visible")
        admin_page.locator("#id_pobierz_z_pbn").click()

        # Sam ISBN przy innym tytule nie wystarcza do wstawienia bez
        # pytania — redaktor wybiera rekord z listy przy przycisku.
        expect(admin_page.locator("#id_pobierz_z_pbn_komunikat")).to_contain_text(
            "wybierz właściwy"
        )
        admin_page.locator(".pobierz-z-pbn-wybierz").first.click()
        # Verify pbn_uid field was populated with the local database record
        expect(admin_page.locator("#id_pbn_uid")).to_have_value(UID_REKORDU)
        expect(admin_page.locator("#id_pobierz_z_pbn")).to_be_hidden()
    finally:
        pub.delete()
