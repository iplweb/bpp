"""Playwright utility functions for tests."""

import logging

from playwright.sync_api import Page

from bpp.util import zaloguj_polkniety_wyjatek

logger = logging.getLogger(__name__)


def wait_for_page_load(
    page: Page, timeout: int = 10000, load_state: str = "domcontentloaded"
):
    """Wait for page to fully load.

    Args:
        page: Playwright Page object
        timeout: Timeout in milliseconds (default 10000)
        load_state: Load state to wait for (default "domcontentloaded").
                   Options: "load", "domcontentloaded", "networkidle".
                   Note: "networkidle" may not work with WebSocket connections.
    """
    page.wait_for_load_state(load_state, timeout=timeout)
    page.wait_for_function("() => document.readyState === 'complete'", timeout=timeout)
    page.wait_for_function("() => document.body !== null", timeout=timeout)


def wait_for_websocket_connection(page: Page, timeout: int = 10000):
    """Wait for WebSocket connection to be established.

    Args:
        page: Playwright Page object
        timeout: Timeout in milliseconds (default 10000)
    """
    page.wait_for_function(
        "() => typeof channelsBroadcast !== 'undefined' && "
        "channelsBroadcast.chatSocket && "
        "channelsBroadcast.chatSocket.readyState === 1",  # WebSocket.OPEN
        timeout=timeout,
    )


def wait_for_channel_subscription(
    channel_name: str, since: float, timeout: float = 5.0
):
    """Block until the Daphne consumer has finished `group_add` for ``channel_name``.

    Daphne completes the TCP handshake (101 Switching Protocols) BEFORE the
    consumer's `connect()` returns — so `wait_for_websocket_connection` can
    succeed while `group_add` is still in flight. A subsequent
    `channel_layer.group_send` would then fan out to an empty group and the
    message would be lost.

    ``group_add`` stores ``time.time()`` as each member's sorted-set score.
    Pass ``since`` = ``time.time()`` taken *before* the WebSocket was opened;
    we then wait for a member whose score is ``>= since``. This skips stale
    leftovers from earlier pytest runs (testcontainers reuse mode keeps the
    Redis container between invocations) while still waiting for THIS
    consumer to subscribe.
    """
    import os
    import time

    import redis

    from django_bpp.channels_prefix import get_channels_prefix

    deadline = time.monotonic() + timeout
    r = redis.Redis(
        host=os.environ.get("DJANGO_BPP_REDIS_HOST", "localhost"),
        port=int(os.environ.get("DJANGO_BPP_REDIS_PORT", 6379)),
    )
    # Must match the prefix Daphne uses in CHANNEL_LAYERS, or we poll the wrong
    # Redis key. channels_redis stores groups as ``{prefix}:group:{name}``.
    group_key = f"{get_channels_prefix()}:group:{channel_name}".encode()
    while time.monotonic() < deadline:
        if r.zcount(group_key, since, "+inf") > 0:
            return
        time.sleep(0.05)
    raise TimeoutError(
        f"Daphne consumer did not subscribe to {channel_name!r} (score>={since}) "
        f"within {timeout}s."
    )


def select_select2_autocomplete(
    page: Page,
    element_id: str,
    value: str,
    wait_for_new_value: bool = True,
    value_before_enter: str = None,
    timeout: int = 10000,
):
    """Fill a Select2 autocomplete control with AJAX support.

    Args:
        page: Playwright Page object
        element_id: ID of the element (without #)
        value: Text to type to search
        wait_for_new_value: Whether to wait for value to change after selection
        value_before_enter: Deprecated, not used
        timeout: Timeout in milliseconds (default 10000)
    """
    # Wait for Select2 to be initialized. Two markup variants coexist:
    #   - django-autocomplete-light: ``<select> + .select2-container`` (sibling)
    #   - vanilla django-admin: ``#select2-{id}-container`` (rendered span)
    # Both are usually present after init. Wait for either to appear, then
    # always click on ``.select2-selection`` (inside the sibling container)
    # — that's the element Select2 actually wires the dropdown toggle to.
    id_selector = f"#select2-{element_id}-container"
    sibling_selector = f"#{element_id} + .select2-container"
    selection_selector = f"#{element_id} + .select2-container .select2-selection"
    page.wait_for_selector(f"{id_selector}, {sibling_selector}", timeout=timeout)

    # Get the underlying select element's current value
    select_selector = f"#{element_id}"
    old_select_value = page.locator(select_selector).input_value()

    # Open the dropdown by clicking on the selection element. Fall back to
    # JS-triggered click if the locator click fails (e.g. element is
    # off-screen on a tall admin form).
    try:
        page.locator(selection_selector).click(timeout=5000)
    except Exception:
        zaloguj_polkniety_wyjatek(
            f"Kliknięcie w element Select2 nie powiodło się, fallback do "
            f"JS-clicku (element_id={element_id})",
            logger=logger,
            do_monitoringu=False,
        )
        page.locator(select_selector).evaluate(
            """element => {
                const sibling = element.nextElementSibling;
                if (sibling && sibling.classList.contains('select2-container')) {
                    sibling.querySelector('.select2-selection').click();
                }
            }"""
        )

    # Wait for dropdown to open
    page.wait_for_selector(".select2-dropdown", state="visible", timeout=timeout)

    # Type the search term using pressSequentially to trigger AJAX search
    search_input = page.locator(".select2-search__field")
    search_input.press_sequentially(value)

    # Wait for AJAX search to complete by checking for loading indicators to disappear
    # Polish text "Trwa wyszukiwanie…" or "Trwa ładowanie…" indicates loading
    page.wait_for_function(
        """() => {
            const results = document.querySelector('.select2-results');
            if (!results) return false;
            const text = results.textContent;
            // Wait until loading messages disappear and we have actual results
            const isLoading = text.includes('Trwa wyszukiwanie')
                           || text.includes('Trwa ładowanie')
                           || text.includes('Searching')
                           || text.includes('Loading');
            const hasResults = document.querySelectorAll(
                '.select2-results__option:not(.loading-results):not(.select2-results__message)'
            ).length > 0;
            return !isLoading && hasResults;
        }""",
        timeout=timeout,
    )

    # Select the result deterministically. Pressing Enter blindly picks the
    # FIRST highlighted option, which under CI timing can be a stale/broader
    # intermediate AJAX result: typing "Aut2…" character-by-character may, when
    # press_sequentially runs slower than Select2's debounce, momentarily show
    # the results for "Aut…" — which also contain a *different* author sharing
    # the prefix. Enter then silently selects that wrong author; the mistake
    # only surfaces later as a unique-constraint violation on submit (two
    # formset rows pointing at the same autor_id). So: prefer clicking the
    # specific option whose visible text contains the full search term. Only if
    # no such option exists — fields where the search term is not a substring
    # of the rendered label, e.g. generated "zapisany jako" name variants — do
    # we fall back to Enter-on-first-highlight.
    option_selector = (
        ".select2-results__option:not(.loading-results):not(.select2-results__message)"
    )
    matching_option = page.locator(option_selector).filter(has_text=value).first
    try:
        matching_option.wait_for(state="visible", timeout=2000)
        matching_option.click()
    except Exception:
        zaloguj_polkniety_wyjatek(
            f"Brak opcji Select2 zawierającej szukaną frazę, fallback do "
            f"Enter na pierwszym wyniku (value={value!r})",
            logger=logger,
            do_monitoringu=False,
        )
        # No option literally containing the search term — fall back to
        # selecting the first/highlighted result via Enter.
        search_input.press("Enter")

    # Wait for the actual signals that selection propagated:
    # (1) Select2 closes the dropdown after Enter, (2) underlying <select>
    # value changes. Both are event-driven — no need for a fixed sleep.
    try:
        page.wait_for_selector(".select2-dropdown", state="hidden", timeout=2000)
    except Exception:
        zaloguj_polkniety_wyjatek(
            "Dropdown Select2 nie zamknął się sam, wymuszam zamknięcie przez JS",
            logger=logger,
            do_monitoringu=False,
        )
        # Force close if still open
        page.evaluate("django.jQuery('.select2-hidden-accessible').select2('close')")

    if wait_for_new_value:
        # Wait for the underlying select value to change
        page.wait_for_function(
            f"() => document.querySelector('{select_selector}').value !== "
            f"'{old_select_value}'",
            timeout=timeout,
        )
    else:
        # No event-driven signal available — wait for next event loop tick
        # so Select2's internal change handlers finish (jQuery 'change'
        # listeners run synchronously, but custom widgets may queue
        # setTimeout(0) callbacks).
        page.wait_for_timeout(0)


def set_select2_value(
    page: Page,
    element_id: str,
    value: str | int,
    label: str | None = None,
    timeout: int = 10000,
):
    """Set a Select2-backed field without exercising its autocomplete.

    Use this only when Select2 is incidental to the behaviour under test. The
    helper adds the option that an AJAX lookup would normally create, selects it,
    emits the same jQuery ``change`` event, and waits for dependent AJAX handlers.
    Tests whose purpose is autocomplete or queryset forwarding must keep using
    :func:`select_select2_autocomplete`.

    Czekamy na klasę ``select2-hidden-accessible``, a NIE tylko na
    ``state="attached"``. Dla wierszy formsetu dodanych dynamicznie (przycisk
    „Dodaj autora z bazy” / ``#dodaj-autora-z-bazy``) django-autocomplete-light inicjalizuje
    widget dopiero w callbacku ``MutationObserver``
    (``autocomplete_light.js``) — czyli asynchronicznie PO wstawieniu
    ``<select>`` do DOM. Sam ``attached`` przepuszcza więc okno, w którym
    ``autorform_dependant.js`` nie zdążył podpiąć handlera ``change``: nasz
    ``trigger('change')`` nie odpala wtedy żadnego AJAX-a, ``jQuery.active``
    od razu wynosi 0 i helper wraca „zielony", mimo że zależne pola
    (jednostka / dyscyplina) nigdy się nie wypełniły. Testy z asercją
    POZYTYWNĄ złapałyby to jako flake, ale testy z asercją NEGATYWNĄ
    (``test_podpowiedzi_dyscyplin_autor_ma_dwie``) przeszłyby wtedy nie
    sprawdziwszy niczego. ``select2`` nadaje tę klasę oryginalnemu
    ``<select>`` przy inicjalizacji, więc jej obecność dowodzi, że widget
    (a z nim handlery ``autocompleteLightInitialize``) jest już gotowy.
    """
    option_value = str(value)
    select = page.locator(f"#{element_id}")
    select.wait_for(state="attached", timeout=timeout)
    page.wait_for_function(
        """(id) => {
            const element = document.getElementById(id);
            return !!element
                && element.classList.contains('select2-hidden-accessible');
        }""",
        arg=element_id,
        timeout=timeout,
    )
    select.evaluate(
        """(element, option) => {
            const existing = Array.from(element.options).find(
                item => item.value === option.value
            );
            const selected = existing || new Option(
                option.label, option.value, true, true
            );
            if (!existing) element.add(selected);
            element.value = option.value;
            django.jQuery(element).trigger('change');
        }""",
        {"value": option_value, "label": label or option_value},
    )
    page.wait_for_function(
        "() => !window.django || !django.jQuery || django.jQuery.active === 0",
        timeout=timeout,
    )
    assert select.input_value() == option_value


def proper_click_element(page: Page, selector: str):
    """Click an element using JavaScript to ensure it's clickable.

    Args:
        page: Playwright Page object
        selector: CSS selector for the element
    """
    # Scroll element into view and click via JavaScript
    page.locator(selector).evaluate(
        """element => {
            element.scrollIntoView();
            element.click();
        }"""
    )


def przejdz_do_zakladki(page: Page, slug: str, timeout: int = 10000):
    """Kliknij zakładkę formularza edycji (grappelli ``grp_tabs``).

    Formularze publikacji w adminie są podzielone na zakładki; pola
    w nieaktywnej zakładce są w DOM-ie, ale niewidoczne, więc Playwright
    nie może ich wypełnić ani kliknąć. Test przełącza zakładkę tak jak
    użytkownik — klikiem w nagłówek — i czeka, aż panel będzie widoczny.

    Slugi (``bpp/admin/helpers/zakladki.py``): ``opis``, ``autorzy``,
    ``punktacja-i-ewaluacja``, ``identyfikatory-i-linki``,
    ``tytuy-i-streszczenia``, ``granty-i-nagrody`` (patent: ``granty``),
    ``repozytorium``, ``adnotacje``.
    """
    zakladka = page.locator(f'a[data-grp-tab="{slug}"]')
    zakladka.click(timeout=timeout)
    page.locator(f'[data-grp-tab-panel="{slug}"].grp-tab-active').wait_for(
        state="visible", timeout=timeout
    )
