import random

import pytest
from django.db import connection, transaction
from django.db.models import Model
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page

from bpp.models import Autor, Jednostka, Zrodlo
from bpp.models.system import (
    Charakter_Formalny,
    Jezyk,
    Status_Korekty,
    Typ_KBN,
    Typ_Odpowiedzialnosci,
)
from django_bpp.playwright_util import przejdz_do_zakladki, set_select2_value

#: Komunikat po zapisaniu, zgodny z rodzajem nazwy modelu.
DODANO = {
    "patent": "został dodany pomyślnie",
    "wydawnictwo_ciagle": "zostało dodane pomyślnie",
    "wydawnictwo_zwarte": "zostało dodane pomyślnie",
}


def set_form_select2_value(
    page: Page, element_id: str, value: Model | str, timeout: int = 10000
):
    """Set an unrelated Select2 field without waiting for its AJAX endpoint.

    These tests exercise responsibility-percentage validation, not autocomplete.
    Dedicated tests cover the Select2 widgets themselves, so driving every lookup
    over HTTP here only multiplies runtime and introduces an unrelated timing flake.

    Selecting an author starts ``autorform_dependant.js`` AJAX. Wait for it before
    filling ``zapisany_jako`` because its completion callback clears that field.

    ``value`` to obiekt modelu (Zrodlo / Autor / Jednostka) ALBO goły string dla
    pól tagowanych typu ``zapisany_jako``. Obiekt przekazujemy wprost, zamiast
    odtwarzać go zapytaniem po nazwie: ``Autor.objects.get(nazwisko=...)``
    rzuciłoby ``MultipleObjectsReturned``, gdyby test kiedykolwiek dostał dwóch
    autorów o tym samym nazwisku — a fikstura ma ten obiekt już pod ręką.
    """
    if isinstance(value, str):
        option_value, label = value, value
    else:
        option_value, label = value.pk, str(value)

    set_select2_value(
        page,
        element_id,
        option_value,
        label=label,
        timeout=timeout,
    )


def force_commit():
    """Force a commit to make data visible to other threads/processes."""
    # Close current connection to force commit
    connection.close()


def _skasuj_trwale(obj):
    """Kasowanie w teardownie musi być NIEODWRACALNE.

    Te testy nie działają w transakcji (``transaction.set_autocommit(True)``
    + live server), więc sprzątają po sobie ręcznie. ``delete()`` publikacji,
    autora czy uczelni jest MIĘKKIE (kosz): wiersz zostaje razem
    z autorstwami ``*_Autor``, które chronią autora przez ``PROTECT`` —
    teardown nie posprzątałby do końca.

    ``hard_delete()`` istnieje na modelach soft-delete; dla pozostałych
    zwykłe ``delete()`` i tak jest twarde.
    """
    from bpp.models import Jednostka

    if isinstance(obj, Jednostka):
        # Jednostki nie kasuje się zwykłym ``delete()`` — tylko serwisowo.
        return Jednostka.objects.filter(pk=obj.pk).hard_delete()
    hard = getattr(obj, "hard_delete", None)
    return hard() if hard is not None else obj.delete()


def create_and_commit_fixtures():
    """Create required system lookup tables and commit to make visible to live server.

    Uses get_or_create and explicit commit to ensure data is visible to
    channels_live_server which runs in a separate thread.

    Note: Models inheriting from NazwaISkrot have unique constraint on 'skrot',
    so we use 'skrot' as the lookup field to avoid IntegrityError.
    """
    # Ensure autocommit is on for this operation
    old_autocommit = transaction.get_autocommit()
    transaction.set_autocommit(True)

    try:
        # Create status_korekty with the expected name (nazwa is the lookup field)
        status, _ = Status_Korekty.objects.get_or_create(nazwa="przed korektą")
        # Create charakter_formalny (skrot is unique, use it as lookup)
        charakter, _ = Charakter_Formalny.objects.get_or_create(
            skrot="BR", defaults={"nazwa": "Broszura", "rodzaj_pbn": None}
        )
        # Create jezyk (skrot is unique, use it as lookup)
        jezyk, _ = Jezyk.objects.get_or_create(
            skrot="pol.", defaults={"nazwa": "polski"}
        )
        # Create typ_kbn (skrot is unique, use it as lookup)
        typ_kbn, _ = Typ_KBN.objects.get_or_create(skrot="PO", defaults={"nazwa": "PO"})
        # Create typ_odpowiedzialnosci (skrot is unique, use it as lookup)
        typ_odp, _ = Typ_Odpowiedzialnosci.objects.get_or_create(
            skrot="aut.", defaults={"nazwa": "autor"}
        )
    finally:
        transaction.set_autocommit(old_autocommit)

    return status, charakter, jezyk, typ_kbn, typ_odp


def create_test_data_and_commit(base_name):
    """Create test data and commit to database for live server visibility.

    Uses unique suffix to avoid conflicts between test runs.
    """
    import uuid

    suffix = str(uuid.uuid4())[:8]

    # Ensure autocommit is on for this operation
    old_autocommit = transaction.get_autocommit()
    transaction.set_autocommit(True)

    try:
        autor = baker.make(Autor, nazwisko=f"Aut{suffix}", imiona="Jan")
        jednostka = baker.make(Jednostka, nazwa=f"Jedn{suffix}")
        zrodlo_obj = baker.make(Zrodlo, nazwa=f"Zr{suffix}")
    finally:
        transaction.set_autocommit(old_autocommit)

    return autor, jednostka, zrodlo_obj


def create_two_authors_and_commit(base_name):
    """Create two authors and related data, then commit for live server visibility.

    Uses unique suffix to avoid conflicts between test runs.
    """
    import uuid

    suffix = str(uuid.uuid4())[:8]

    # Ensure autocommit is on for this operation
    old_autocommit = transaction.get_autocommit()
    transaction.set_autocommit(True)

    try:
        autor1 = baker.make(Autor, nazwisko=f"Aut1{suffix}", imiona="Jan")
        autor2 = baker.make(Autor, nazwisko=f"Aut2{suffix}", imiona="Anna")
        jednostka = baker.make(Jednostka, nazwa=f"Jedn{suffix}")
        zrodlo_obj = baker.make(Zrodlo, nazwa=f"Zr{suffix}")
    finally:
        transaction.set_autocommit(old_autocommit)

    return autor1, autor2, jednostka, zrodlo_obj


def select_first_option(admin_page, selector):
    """Select first non-empty option from a select element."""
    options = admin_page.locator(f"{selector} option").all()
    for opt in options:
        val = opt.get_attribute("value")
        if val:
            admin_page.select_option(selector, value=val)
            return True
    return False


def select_charakter_formalny(admin_page):
    """Select charakter formalny, preferring 'Broszura' if available."""
    if not admin_page.query_selector("#id_charakter_formalny"):
        return
    available_options = admin_page.locator("#id_charakter_formalny option").all()
    if len(available_options) <= 1:
        return
    for option in available_options:
        text_content = option.text_content()
        if "Broszura" in text_content:
            admin_page.select_option(
                "#id_charakter_formalny", value=option.get_attribute("value")
            )
            return
    # Fallback to first non-empty option
    for option in available_options:
        val = option.get_attribute("value")
        if val:
            admin_page.select_option("#id_charakter_formalny", value=val)
            return


@pytest.mark.serial
@pytest.mark.django_db
@pytest.mark.parametrize(
    "klass", ["wydawnictwo_ciagle", "wydawnictwo_zwarte", "patent"]
)
def test_procent_odpowiedzialnosci_baseModel_AutorFormset_jeden_autor(  # noqa: C901
    channels_live_server_per_test,
    admin_page_per_test: Page,
    transactional_db,
    klass,
):
    """Test single author with 100% responsibility validates correctly.

    Uses explicit COMMIT to make data visible to live server.
    """
    channels_live_server = channels_live_server_per_test
    admin_page = admin_page_per_test
    # Create system fixtures and commit
    create_and_commit_fixtures()

    # Create test data and commit (unique names per run)
    autor, jednostka, zrodlo_obj = create_test_data_and_commit("test1")

    url = channels_live_server.url + reverse(f"admin:bpp_{klass}_add")

    # Navigate to page
    admin_page.goto(url)
    admin_page.wait_for_load_state("domcontentloaded")

    # Fill admin form
    admin_page.fill("#id_tytul_oryginalny", "tytul oryginalny")

    if admin_page.query_selector("#id_zrodlo"):
        set_form_select2_value(admin_page, "id_zrodlo", zrodlo_obj, timeout=4000)

    if admin_page.query_selector("#id_jezyk"):
        select_first_option(admin_page, "#id_jezyk")

    select_charakter_formalny(admin_page)

    if admin_page.query_selector("#id_typ_kbn"):
        select_first_option(admin_page, "#id_typ_kbn")

    admin_page.select_option("#id_status_korekty", label="przed korektą")
    admin_page.fill("#id_rok", str(random.randint(1, 2100)))

    # Add autor inline
    przejdz_do_zakladki(admin_page, "autorzy")
    admin_page.wait_for_selector(".grp-add-handler", state="visible", timeout=10000)
    add_buttons = admin_page.locator(".grp-add-handler").all()
    for button in add_buttons:
        if button.is_visible() and "powiązanie autora" in button.text_content():
            button.click()
            break

    admin_page.wait_for_selector(
        "#id_autorzy_set-0-autor", state="visible", timeout=10000
    )

    # Fill admin inline
    set_form_select2_value(admin_page, "id_autorzy_set-0-autor", autor, timeout=4000)
    set_form_select2_value(
        admin_page, "id_autorzy_set-0-jednostka", jednostka, timeout=4000
    )
    set_form_select2_value(
        admin_page, "id_autorzy_set-0-zapisany_jako", "Kopara", timeout=4000
    )
    # Select typ_odpowiedzialnosci (responsibility type)
    if admin_page.query_selector("#id_autorzy_set-0-typ_odpowiedzialnosci"):
        admin_page.select_option(
            "#id_autorzy_set-0-typ_odpowiedzialnosci", label="autor"
        )
    admin_page.fill("#id_autorzy_set-0-procent", "100.00")

    # Submit form
    admin_page.evaluate('django.jQuery("input[type=submit].grp-default").click()')
    admin_page.wait_for_load_state("domcontentloaded", timeout=10000)

    # Check success
    admin_page.wait_for_function(
        f"() => document.body && document.body.textContent.includes('{DODANO[klass]}')",
        timeout=10000,
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    "klass", ["wydawnictwo_ciagle", "wydawnictwo_zwarte", "patent"]
)
def test_procent_odpowiedzialnosci_baseModel_AutorFormset_problem_jeden_autor(  # noqa: C901
    channels_live_server,
    admin_page: Page,
    transactional_db,
    klass,
):
    """Test single author with invalid percentage (100.01%) fails validation."""
    # Create system fixtures and commit
    create_and_commit_fixtures()

    # Create test data and commit (unique names per run)
    autor, jednostka, zrodlo_obj = create_test_data_and_commit("test2")

    url = channels_live_server.url + reverse(f"admin:bpp_{klass}_add")

    # Navigate to page
    admin_page.goto(url)
    admin_page.wait_for_load_state("domcontentloaded")

    # Fill admin form
    admin_page.fill("#id_tytul_oryginalny", "tytul oryginalny")

    if admin_page.query_selector("#id_zrodlo"):
        set_form_select2_value(admin_page, "id_zrodlo", zrodlo_obj, timeout=4000)

    if admin_page.query_selector("#id_jezyk"):
        select_first_option(admin_page, "#id_jezyk")

    select_charakter_formalny(admin_page)

    if admin_page.query_selector("#id_typ_kbn"):
        select_first_option(admin_page, "#id_typ_kbn")

    admin_page.select_option("#id_status_korekty", label="przed korektą")
    admin_page.fill("#id_rok", str(random.randint(1, 2100)))

    # Add autor inline
    przejdz_do_zakladki(admin_page, "autorzy")
    admin_page.wait_for_selector(".grp-add-handler", state="visible", timeout=10000)
    add_buttons = admin_page.locator(".grp-add-handler").all()
    for button in add_buttons:
        if button.is_visible() and "powiązanie autora" in button.text_content():
            button.click()
            break

    admin_page.wait_for_selector(
        "#id_autorzy_set-0-autor", state="visible", timeout=10000
    )

    # Fill admin inline with INVALID percentage (100.01 instead of 100.00)
    set_form_select2_value(admin_page, "id_autorzy_set-0-autor", autor, timeout=4000)
    set_form_select2_value(
        admin_page, "id_autorzy_set-0-jednostka", jednostka, timeout=4000
    )
    set_form_select2_value(
        admin_page, "id_autorzy_set-0-zapisany_jako", "Kopara", timeout=4000
    )
    # Select typ_odpowiedzialnosci (responsibility type)
    if admin_page.query_selector("#id_autorzy_set-0-typ_odpowiedzialnosci"):
        admin_page.select_option(
            "#id_autorzy_set-0-typ_odpowiedzialnosci", label="autor"
        )
    admin_page.fill("#id_autorzy_set-0-procent", "100.01")

    # Submit form
    admin_page.evaluate('django.jQuery("input[type=submit].grp-default").click()')
    admin_page.wait_for_load_state("domcontentloaded", timeout=10000)

    # Check failure
    admin_page.wait_for_function(
        "() => document.body && document.body.textContent.includes('Prosimy poprawić')",
        timeout=10000,
    )


@pytest.mark.serial
@pytest.mark.django_db
@pytest.mark.parametrize(
    "klass", ["wydawnictwo_ciagle", "wydawnictwo_zwarte", "patent"]
)
def test_procent_odpowiedzialnosci_baseModel_AutorFormset_dwoch_autorow(  # noqa: C901
    channels_live_server_per_test,
    admin_page_per_test: Page,
    transactional_db,
    klass,
):
    """Test two authors with 50%+50% responsibility validates correctly."""
    channels_live_server = channels_live_server_per_test
    admin_page = admin_page_per_test
    # Create system fixtures and commit
    create_and_commit_fixtures()

    # Create test data and commit (unique names per run)
    autor1, autor2, jednostka, zrodlo_obj = create_two_authors_and_commit("test3")

    url = channels_live_server.url + reverse(f"admin:bpp_{klass}_add")

    # Navigate to page
    admin_page.goto(url)
    admin_page.wait_for_load_state("domcontentloaded")

    # Fill admin form
    admin_page.fill("#id_tytul_oryginalny", "tytul oryginalny")

    if admin_page.query_selector("#id_zrodlo"):
        set_form_select2_value(admin_page, "id_zrodlo", zrodlo_obj, timeout=4000)

    if admin_page.query_selector("#id_jezyk"):
        select_first_option(admin_page, "#id_jezyk")

    select_charakter_formalny(admin_page)

    if admin_page.query_selector("#id_typ_kbn"):
        select_first_option(admin_page, "#id_typ_kbn")

    admin_page.select_option("#id_status_korekty", label="przed korektą")
    admin_page.fill("#id_rok", str(random.randint(1, 2100)))

    # Add first author inline (50%)
    przejdz_do_zakladki(admin_page, "autorzy")
    admin_page.wait_for_selector(".grp-add-handler", state="visible", timeout=10000)
    add_buttons = admin_page.locator(".grp-add-handler").all()
    for button in add_buttons:
        if button.is_visible() and "powiązanie autora" in button.text_content():
            button.click()
            break

    admin_page.wait_for_selector(
        "#id_autorzy_set-0-autor", state="visible", timeout=10000
    )

    # Fill first author (50%)
    set_form_select2_value(admin_page, "id_autorzy_set-0-autor", autor1, timeout=4000)
    set_form_select2_value(
        admin_page, "id_autorzy_set-0-jednostka", jednostka, timeout=4000
    )
    set_form_select2_value(
        admin_page, "id_autorzy_set-0-zapisany_jako", "Kopara1", timeout=4000
    )
    # Select typ_odpowiedzialnosci (responsibility type)
    if admin_page.query_selector("#id_autorzy_set-0-typ_odpowiedzialnosci"):
        admin_page.select_option(
            "#id_autorzy_set-0-typ_odpowiedzialnosci", label="autor"
        )
    admin_page.fill("#id_autorzy_set-0-procent", "50.00")

    # Add second author inline (50%)
    add_buttons = admin_page.locator(".grp-add-handler").all()
    for button in add_buttons:
        if button.is_visible() and "powiązanie autora" in button.text_content():
            button.click()
            break

    admin_page.wait_for_selector(
        "#id_autorzy_set-1-autor", state="visible", timeout=10000
    )

    # Fill second author (50%)
    set_form_select2_value(admin_page, "id_autorzy_set-1-autor", autor2, timeout=4000)
    set_form_select2_value(
        admin_page, "id_autorzy_set-1-jednostka", jednostka, timeout=4000
    )
    set_form_select2_value(
        admin_page, "id_autorzy_set-1-zapisany_jako", "Kopara2", timeout=4000
    )
    # Select typ_odpowiedzialnosci (responsibility type)
    if admin_page.query_selector("#id_autorzy_set-1-typ_odpowiedzialnosci"):
        admin_page.select_option(
            "#id_autorzy_set-1-typ_odpowiedzialnosci", label="autor"
        )
    admin_page.fill("#id_autorzy_set-1-procent", "50.00")

    # Submit form
    admin_page.evaluate('django.jQuery("input[type=submit].grp-default").click()')
    admin_page.wait_for_load_state("domcontentloaded", timeout=10000)

    # Check success
    admin_page.wait_for_function(
        f"() => document.body && document.body.textContent.includes('{DODANO[klass]}')",
        timeout=10000,
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    "klass", ["wydawnictwo_ciagle", "wydawnictwo_zwarte", "patent"]
)
def test_procent_odpowiedzialnosci_baseModel_AutorFormset_problem_dwoch_autorow(  # noqa: C901
    channels_live_server,
    admin_page: Page,
    transactional_db,
    klass,
):
    """Test two authors with invalid percentage (50%+50.01%=100.01%) fails validation."""
    # Create system fixtures and commit
    create_and_commit_fixtures()

    # Create test data and commit (unique names per run)
    autor1, autor2, jednostka, zrodlo_obj = create_two_authors_and_commit("test5")

    url = channels_live_server.url + reverse(f"admin:bpp_{klass}_add")

    # Navigate to page
    admin_page.goto(url)
    admin_page.wait_for_load_state("domcontentloaded")

    # Fill admin form
    admin_page.fill("#id_tytul_oryginalny", "tytul oryginalny")

    if admin_page.query_selector("#id_zrodlo"):
        set_form_select2_value(admin_page, "id_zrodlo", zrodlo_obj, timeout=4000)

    if admin_page.query_selector("#id_jezyk"):
        select_first_option(admin_page, "#id_jezyk")

    select_charakter_formalny(admin_page)

    if admin_page.query_selector("#id_typ_kbn"):
        select_first_option(admin_page, "#id_typ_kbn")

    admin_page.select_option("#id_status_korekty", label="przed korektą")
    admin_page.fill("#id_rok", str(random.randint(1, 2100)))

    # Add first author inline (50%)
    przejdz_do_zakladki(admin_page, "autorzy")
    admin_page.wait_for_selector(".grp-add-handler", state="visible", timeout=10000)
    add_buttons = admin_page.locator(".grp-add-handler").all()
    for button in add_buttons:
        if button.is_visible() and "powiązanie autora" in button.text_content():
            button.click()
            break

    admin_page.wait_for_selector(
        "#id_autorzy_set-0-autor", state="visible", timeout=10000
    )

    # Fill first author (50%)
    set_form_select2_value(admin_page, "id_autorzy_set-0-autor", autor1, timeout=4000)
    set_form_select2_value(
        admin_page, "id_autorzy_set-0-jednostka", jednostka, timeout=4000
    )
    set_form_select2_value(
        admin_page, "id_autorzy_set-0-zapisany_jako", "Kopara1", timeout=4000
    )
    # Select typ_odpowiedzialnosci (responsibility type)
    if admin_page.query_selector("#id_autorzy_set-0-typ_odpowiedzialnosci"):
        admin_page.select_option(
            "#id_autorzy_set-0-typ_odpowiedzialnosci", label="autor"
        )
    admin_page.fill("#id_autorzy_set-0-procent", "50.00")

    # Add second author inline (50.01% - INVALID, total exceeds 100%)
    add_buttons = admin_page.locator(".grp-add-handler").all()
    for button in add_buttons:
        if button.is_visible() and "powiązanie autora" in button.text_content():
            button.click()
            break

    admin_page.wait_for_selector(
        "#id_autorzy_set-1-autor", state="visible", timeout=10000
    )

    # Fill second author (50.01% - INVALID)
    set_form_select2_value(admin_page, "id_autorzy_set-1-autor", autor2, timeout=4000)
    set_form_select2_value(
        admin_page, "id_autorzy_set-1-jednostka", jednostka, timeout=4000
    )
    set_form_select2_value(
        admin_page, "id_autorzy_set-1-zapisany_jako", "Kopara2", timeout=4000
    )
    # Select typ_odpowiedzialnosci (responsibility type)
    if admin_page.query_selector("#id_autorzy_set-1-typ_odpowiedzialnosci"):
        admin_page.select_option(
            "#id_autorzy_set-1-typ_odpowiedzialnosci", label="autor"
        )
    admin_page.fill("#id_autorzy_set-1-procent", "50.01")

    # Submit form
    admin_page.evaluate('django.jQuery("input[type=submit].grp-default").click()')
    admin_page.wait_for_load_state("domcontentloaded", timeout=10000)

    # Check failure - form should not validate with 100.01% total
    admin_page.wait_for_function(
        "() => document.body && document.body.textContent.includes('Prosimy poprawić')",
        timeout=10000,
    )


@pytest.mark.serial
@pytest.mark.django_db
@pytest.mark.parametrize(
    "klass", ["wydawnictwo_ciagle", "wydawnictwo_zwarte", "patent"]
)
def test_procent_odpowiedzialnosci_baseModel_AutorFormset_dobrze_potem_zle_dwoch_autorow(  # noqa: C901, E501
    channels_live_server_per_test,
    admin_page_per_test: Page,
    transactional_db,
    klass,
):
    """Test valid submission followed by invalid edit (good then bad)."""
    from django.apps import apps

    channels_live_server = channels_live_server_per_test
    admin_page = admin_page_per_test
    # Create system fixtures and commit
    create_and_commit_fixtures()

    # Create test data and commit (unique names per run)
    autor1, autor2, jednostka, zrodlo_obj = create_two_authors_and_commit("test4")

    # Track created objects for cleanup
    created_objects = [autor1, autor2, jednostka, zrodlo_obj]
    created_publication = None

    try:
        url = channels_live_server.url + reverse(f"admin:bpp_{klass}_add")

        # Navigate to page
        admin_page.goto(url)
        admin_page.wait_for_load_state("domcontentloaded")

        # Fill admin form
        admin_page.fill("#id_tytul_oryginalny", "tytul oryginalny")

        if admin_page.query_selector("#id_zrodlo"):
            set_form_select2_value(admin_page, "id_zrodlo", zrodlo_obj, timeout=4000)

        if admin_page.query_selector("#id_jezyk"):
            select_first_option(admin_page, "#id_jezyk")

        select_charakter_formalny(admin_page)

        if admin_page.query_selector("#id_typ_kbn"):
            select_first_option(admin_page, "#id_typ_kbn")

        admin_page.select_option("#id_status_korekty", label="przed korektą")
        admin_page.fill("#id_rok", str(random.randint(1, 2100)))

        # Add first author with 50% responsibility
        przejdz_do_zakladki(admin_page, "autorzy")
        admin_page.wait_for_selector(".grp-add-handler", state="visible", timeout=10000)
        add_buttons = admin_page.locator(".grp-add-handler").all()
        for button in add_buttons:
            if button.is_visible() and "powiązanie autora" in button.text_content():
                button.click()
                break

        admin_page.wait_for_selector(
            "#id_autorzy_set-0-autor", state="visible", timeout=10000
        )

        set_form_select2_value(
            admin_page, "id_autorzy_set-0-autor", autor1, timeout=4000
        )
        set_form_select2_value(
            admin_page, "id_autorzy_set-0-jednostka", jednostka, timeout=4000
        )
        set_form_select2_value(
            admin_page, "id_autorzy_set-0-zapisany_jako", "Kopara1", timeout=4000
        )
        # Select typ_odpowiedzialnosci (responsibility type)
        if admin_page.query_selector("#id_autorzy_set-0-typ_odpowiedzialnosci"):
            admin_page.select_option(
                "#id_autorzy_set-0-typ_odpowiedzialnosci", label="autor"
            )
        admin_page.fill("#id_autorzy_set-0-procent", "50.00")

        # Add second author with 50% responsibility
        add_buttons = admin_page.locator(".grp-add-handler").all()
        for button in add_buttons:
            if button.is_visible() and "powiązanie autora" in button.text_content():
                button.click()
                break

        admin_page.wait_for_selector(
            "#id_autorzy_set-1-autor", state="visible", timeout=10000
        )

        set_form_select2_value(
            admin_page, "id_autorzy_set-1-autor", autor2, timeout=4000
        )
        set_form_select2_value(
            admin_page, "id_autorzy_set-1-jednostka", jednostka, timeout=4000
        )
        set_form_select2_value(
            admin_page, "id_autorzy_set-1-zapisany_jako", "Kopara2", timeout=4000
        )
        # Select typ_odpowiedzialnosci (responsibility type)
        if admin_page.query_selector("#id_autorzy_set-1-typ_odpowiedzialnosci"):
            admin_page.select_option(
                "#id_autorzy_set-1-typ_odpowiedzialnosci", label="autor"
            )
        admin_page.fill("#id_autorzy_set-1-procent", "50.00")

        # Self-healing guard against the historical select2 flake: under parallel
        # CI load the row-1 autor select occasionally ends up pointing at autor1
        # (same value as row 0), which then blows up server-side as a
        # UniqueViolation on (rekord, autor, typ_odpowiedzialnosci) — surfacing
        # only as an opaque 500 + wait_for_function timeout. If we detect two rows
        # with the same autor before submit, re-select autor2 and re-check.
        for _ in range(3):
            autor0 = admin_page.locator("#id_autorzy_set-0-autor").input_value()
            autor1_val = admin_page.locator("#id_autorzy_set-1-autor").input_value()
            if autor0 != autor1_val:
                break
            set_form_select2_value(
                admin_page, "id_autorzy_set-1-autor", autor2, timeout=4000
            )
        assert (
            admin_page.locator("#id_autorzy_set-0-autor").input_value()
            != admin_page.locator("#id_autorzy_set-1-autor").input_value()
        ), (
            "Oba wiersze formsetu wskazują tego samego autora — select2 nie "
            "wybrał autor2 (regresja flaka pod obciążeniem). Submit dałby 500 "
            "(UniqueViolation na rekord/autor/typ_odpowiedzialnosci)."
        )

        # Submit form - should succeed
        admin_page.evaluate('django.jQuery("input[type=submit].grp-default").click()')
        admin_page.wait_for_load_state("domcontentloaded", timeout=10000)

        # Check success
        admin_page.wait_for_function(
            f"() => document.body && document.body.textContent.includes('{DODANO[klass]}')",
            timeout=10000,
        )

        # Get the saved record and navigate to edit page. Fetch by autor1 (a
        # uuid-unique author created only for this test) instead of
        # ``.objects.first()`` — the live-server DB is committed and shared across
        # tests in the session, so ``.first()`` can return an unrelated
        # publication left behind by a sibling test running in parallel.
        model = apps.get_app_config("bpp").get_model(klass)
        created_publication = model.objects.filter(autorzy=autor1).distinct().get()
        url = channels_live_server.url + reverse(
            f"admin:bpp_{klass}_change", args=(created_publication.pk,)
        )

        admin_page.goto(url)
        admin_page.wait_for_load_state("domcontentloaded")

        # Change first author's percentage to 50.01% (making total 100.01%)
        przejdz_do_zakladki(admin_page, "autorzy")
        admin_page.fill("#id_autorzy_set-0-procent", "50.01")

        # Submit form - should fail
        admin_page.evaluate('django.jQuery("input[type=submit].grp-default").click()')
        admin_page.wait_for_load_state("domcontentloaded", timeout=10000)

        # Check failure
        admin_page.wait_for_function(
            "() => document.body && document.body.textContent.includes("
            "'Prosimy poprawić')",
            timeout=10000,
        )

    finally:
        # Cleanup: delete created objects in reverse order (publications first,
        # then related objects) to handle foreign key constraints
        old_autocommit = transaction.get_autocommit()
        transaction.set_autocommit(True)
        try:
            # Delete created publication first (has foreign keys to other objects)
            if created_publication is not None:
                _skasuj_trwale(created_publication)

            # Delete test data objects
            for obj in reversed(created_objects):
                _skasuj_trwale(obj)
        finally:
            transaction.set_autocommit(old_autocommit)
