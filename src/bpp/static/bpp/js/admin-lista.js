/**
 * Lista zmian w panelu /admin/ (admin/change_list.html): wysuwany panel
 * filtrów (przypinanie, htmx, komunikaty w trakcie filtrowania),
 * wyszukiwanie DjangoQL, ponowna inicjalizacja po podmianie treści przez htmx.
 *
 * Dawniej skrypt inline w admin/change_list.html (ostra CSP,
 * docs/deweloper/csp.md).
 */
// Use proper jQuery reference - check for grp.jQuery first, then fallbacks
(function () {
    // Find available jQuery - prioritize grp.jQuery for Grappelli compatibility
    var $ = window.grp && window.grp.jQuery ? window.grp.jQuery :
           (window.django && window.django.jQuery ? window.django.jQuery : window.jQuery);

    if (!$) {
        console.error('jQuery not found - filter panel cannot be initialized');
        return;
    }

    // Storage key for pin state
    var STORAGE_KEY = 'bpp_filter_panel_pinned';

    // Global function to initialize or re-initialize DjangoQL search
    // This function can be called after HTMX content swaps
    window.initDjangoQLSearch = function() {
        // Check if DjangoQL is available
        if (typeof window.DjangoQL === 'undefined') {
            return;
        }

        // Check if search input exists and hasn't been converted to textarea yet
        var searchInput = document.querySelector('input[name=q]');
        if (!searchInput) {
            // Already converted to textarea or doesn't exist
            return;
        }

        // Check if already initialized (input should be converted to textarea)
        var searchTextarea = document.querySelector('textarea[name=q]');
        if (searchTextarea) {
            // Already initialized
            return;
        }

        // DjangoQL initialization logic (based on completion_admin.js)
        var QLParamName = 'q-l';
        var QLEnabled;
        var QLEnabledInURL;
        var originalPlaceholder = searchInput.placeholder;
        var QLPlaceholder = 'Zaawansowane wyszukiwanie z użyciem języka zapytań';

        // Check URL params for QL state
        function parseQueryString() {
            var qs = window.location.search.substring(1);
            var result = {};
            var vars = qs.split('&');
            for (var i = 0; i < vars.length; i++) {
                var pair = vars[i].split('=');
                var key = decodeURIComponent(pair[0]);
                if (key) {
                    result[key] = decodeURIComponent(pair[1] || '');
                }
            }
            return result;
        }

        QLEnabledInURL = parseQueryString()[QLParamName];
        if (QLEnabledInURL === 'on') {
            QLEnabled = true;
        } else if (QLEnabledInURL === 'off') {
            QLEnabled = false;
        } else {
            QLEnabled = Boolean(window.DjangoQL._toggleOnByDefault);
        }

        // Create textarea to replace input
        var textarea = document.createElement('textarea');
        textarea.value = searchInput.value;
        textarea.id = searchInput.id;
        textarea.name = searchInput.name;
        textarea.rows = 1;
        textarea.placeholder = QLEnabled ? QLPlaceholder : originalPlaceholder;
        textarea.setAttribute('maxlength', 2000);

        // Insert textarea before input
        searchInput.parentNode.insertBefore(textarea, searchInput);

        // Remove original input
        searchInput.parentNode.removeChild(searchInput);
        // Don't auto-focus during re-initialization to avoid disrupting user workflow

        // Initialize DjangoQL instance
        var djangoQL = new window.DjangoQL({
            completionEnabled: QLEnabled,
            introspections: 'introspect/',
            syntaxHelp: 'djangoql-syntax/',
            selector: 'textarea[name=q]',
            autoResize: true
        });

        // If toggle is enabled, set up toggle functionality
        if (window.DjangoQL._enableToggle) {
            var QLInput = document.querySelector('input[name=' + QLParamName + ']');
            if (!QLInput) {
                QLInput = document.createElement('input');
                QLInput.type = 'hidden';
                QLInput.name = QLParamName;
                textarea.parentNode.insertBefore(QLInput, textarea);
            }
            QLInput.value = QLEnabled ? 'on' : 'off';

            var QLToggle = document.createElement('input');
            QLToggle.type = 'checkbox';
            QLToggle.checked = QLEnabled;
            QLToggle.className = 'djangoql-toggle';
            QLToggle.title = QLPlaceholder;
            QLToggle.onchange = function(e) {
                if (e.target.checked) {
                    djangoQL.enableCompletion();
                    QLInput.value = 'on';
                    textarea.placeholder = QLPlaceholder;
                    textarea.focus();
                    djangoQL.popupCompletion();
                } else {
                    djangoQL.disableCompletion();
                    QLInput.value = 'off';
                    textarea.placeholder = originalPlaceholder;
                    textarea.focus();
                }
            };
            textarea.parentNode.insertBefore(QLToggle, textarea);
        }
    };

    // Track loading indicator timing (shared across event listeners)
    var loadingStartTime = null;
    var minLoadingTime = 500; // Minimum display time in milliseconds

    // Function to initialize filter panel
    function initFilterPanel() {
        var $filterPanel = $('#filter-panel');
        var $filterOverlay = $('#filter-panel-overlay');
        var $filterPinBtn = $('#filter-panel-pin');
        var $body = $('body');

        // Check if panel should be pinned on load
        var isPinned = localStorage.getItem(STORAGE_KEY) === 'true';

        // Open filter panel
        function openFilterPanel(skipAnimation) {
            if (skipAnimation) {
                $filterPanel.addClass('pinned-no-animation');
            }
            $filterPanel.addClass('active');

            // Only add active class to overlay if it's not already active
            // This prevents flash during HTMX re-initialization
            if (!$filterOverlay.hasClass('active')) {
                $filterOverlay.addClass('active');
            }

            $body.addClass('filter-panel-open');

            // Remove no-animation class after a brief moment
            if (skipAnimation) {
                setTimeout(function () {
                    $filterPanel.removeClass('pinned-no-animation');
                }, 50);
            }
        }

        // Close filter panel
        function closeFilterPanel() {
            if (!isPinned) {
                $filterPanel.removeClass('active');
                $filterOverlay.removeClass('active');
                $body.removeClass('filter-panel-open');
            }
        }

        // Toggle pin state
        function togglePin() {
            isPinned = !isPinned;
            localStorage.setItem(STORAGE_KEY, isPinned.toString());
            $filterPinBtn.toggleClass('pinned', isPinned);

            if (isPinned) {
                $filterPinBtn.attr('title', 'Odepnij panel (panel pozostanie otwarty)');
            } else {
                $filterPinBtn.attr('title', 'Przypnij panel (panel pozostanie otwarty po przeładowaniu)');
            }
        }

        // Initialize pin button state and open if pinned (without animation)
        if (isPinned) {
            $filterPinBtn.addClass('pinned');
            $filterPinBtn.attr('title', 'Odepnij panel (panel pozostanie otwarty)');

            // Only open panel if it's not already open (prevents shake during HTMX re-init)
            if (!$filterPanel.hasClass('active')) {
                openFilterPanel(true);  // Skip animation on page load
            }
        } else {
            $filterPinBtn.attr('title', 'Przypnij panel (panel pozostanie otwarty po przeładowaniu)');
        }

        // Open filter panel on button click
        $('#filter-panel-toggle').click(function (e) {
            e.preventDefault();
            openFilterPanel();
        });

        // Pin button click
        $filterPinBtn.click(function (e) {
            e.preventDefault();
            togglePin();
        });

        // Close button - unpin if needed and close
        $('#filter-panel-close').click(function (e) {
            e.preventDefault();
            // Unpin if currently pinned
            if (isPinned) {
                isPinned = false;
                localStorage.setItem(STORAGE_KEY, 'false');
                $filterPinBtn.removeClass('pinned');
                $filterPinBtn.attr('title', 'Przypnij panel (panel pozostanie otwarty po przeładowaniu)');
            }
            // Always close the panel (force close, bypassing isPinned check)
            $filterPanel.removeClass('active');
            $filterOverlay.removeClass('active');
            $body.removeClass('filter-panel-open');
        });

        // Overlay click - unpin and close
        $filterOverlay.click(function (e) {
            e.preventDefault();
            // Unpin if currently pinned
            if (isPinned) {
                isPinned = false;
                localStorage.setItem(STORAGE_KEY, 'false');
                $filterPinBtn.removeClass('pinned');
                $filterPinBtn.attr('title', 'Przypnij panel (panel pozostanie otwarty po przeładowaniu)');
            }
            // Close the panel
            closeFilterPanel();
        });

        // Close on Escape key - unpin if needed and close
        $(document).keyup(function (e) {
            if (e.key === "Escape" && $filterPanel.hasClass('active')) {
                // Unpin if currently pinned
                if (isPinned) {
                    isPinned = false;
                    localStorage.setItem(STORAGE_KEY, 'false');
                    $filterPinBtn.removeClass('pinned');
                    $filterPinBtn.attr('title', 'Przypnij panel (panel pozostanie otwarty po przeładowaniu)');
                }
                closeFilterPanel();
            }
        });

        // Reset button - clears all filters using HTMX
        $('#filter-panel-reset').attr('hx-get', window.location.pathname);
        $('#filter-panel-reset').attr('hx-target', '#grp-content-container');
        $('#filter-panel-reset').attr('hx-select', '#grp-content-container');
        $('#filter-panel-reset').attr('hx-swap', 'innerHTML swap:0.3s');
        $('#filter-panel-reset').attr('hx-push-url', 'true');
        $('#filter-panel-reset').attr('hx-indicator', '#filter-loading-indicator');

        // Przycisk jest tylko na listach z filtrami. htmx.process(undefined)
        // rzuca wyjątek i przerywa całą dalszą inicjalizację listy.
        var resetBtn = $('#filter-panel-reset')[0];
        if (resetBtn && typeof htmx !== 'undefined') {
            htmx.process(resetBtn);
        }

        // Handle collapsible filter titles
        $('.filter-collapsible').on('click', function () {
            var $title = $(this);
            var filterId = $title.data('filter-id');
            var $options = $('#' + filterId);
            var $icon = $title.find('.filter-toggle-icon');

            // Toggle collapsed state
            $title.toggleClass('collapsed');
            $options.toggleClass('collapsed');

            // Toggle icon between down and right arrows
            if ($title.hasClass('collapsed')) {
                $icon.text('▶');  // Right arrow for collapsed
            } else {
                $icon.text('▼');  // Down arrow for expanded

            }
        });

        // Komunikaty podczas filtrowania: stonowane, z lekkim uśmiechem,
        // bez przytyków (do ministerstwa, wydawców, ewaluacji) i bez
        // tekstów, które można wziąć za komunikat o błędzie.
        const loadingMessages = [
            "Filtruję rekordy...",
            "Przeglądam katalog...",
            "Szukam igły w stogu publikacji...",
            "Wertuję punkty ministerialne...",
            "Przeglądam afiliacje...",
            "Zestawiam autorów z jednostkami...",
            "Sprawdzam numery ISSN...",
            "Przekładam fiszki...",
            "Budzę uśpione cytowania...",
            "Przekonuję bazę do współpracy...",
            "Układam wyniki na półce...",
            "Porządkuję bibliografię...",
            "Zaglądam do kartoteki...",
            "Odkurzam stare roczniki...",
            "Liczę strony i tomy...",
            "Sprawdzam, kto z kim publikował...",
            "Przewracam kartki czasopism...",
            "Dopasowuję dyscypliny...",
            "Zbieram rekordy w jedno miejsce...",
            "Sortuję po alfabecie i latach...",
            "Przeglądam półkę z monografiami...",
            "Szukam we właściwej szufladzie...",
            "Jeszcze chwilka...",

            // Wskazówki — tylko funkcje dostępne na KAŻDEJ liście admina.
            "Wskazówka: przypnij panel filtrów pinezką, a zostanie " +
                "otwarty po przeładowaniu strony.",
            "Wskazówka: klawisz Esc zamyka panel filtrów.",
            "Wskazówka: kliknięcie w wiersz otwiera rekord, " +
                "z Ctrl (⌘ na Macu) — w nowej karcie.",
            "Wskazówka: wiersz wybrany klawiaturą otworzysz " +
                "Enterem lub spacją.",
            "Wskazówka: klawisz ? otwiera okno pomocy technicznej."
        ];

        // Function to get random loading message
        function getRandomLoadingMessage() {
            return loadingMessages[Math.floor(Math.random() * loadingMessages.length)];
        }

        // Handle HTMX events for filter panel
        document.body.addEventListener('htmx:beforeRequest', function (evt) {
            // Check if this is a filter selection or reset that should show loading indicator
            var isFilterSelection = evt.detail.elt.classList.contains('filter-option-link');
            var isFilterReset = evt.detail.elt.classList.contains('filter-panel-reset') ||
                               evt.detail.elt.id === 'filter-panel-reset';

            // Only show loading overlay and indicator for filter selections and reset
            if (isFilterSelection || isFilterReset) {
                // Track when loading started
                loadingStartTime = Date.now();

                // Show loading overlay to block clicks
                var loadingOverlay = document.getElementById('loading-overlay');
                if (loadingOverlay) {
                    loadingOverlay.classList.add('htmx-request');
                }

                // Update loading message with random text
                var loadingIndicator = document.getElementById('filter-loading-indicator');
                if (loadingIndicator) {
                    // Add class for minimum display time
                    loadingIndicator.classList.add('min-display-time');

                    var textSpan = loadingIndicator.querySelector('span');
                    if (textSpan) {
                        // Wielokropek tylko dla tekstów bez kropki na końcu
                        // (wskazówki kończą się zwykłą kropką).
                        var message = getRandomLoadingMessage();
                        if (!message.endsWith('.')) {
                            message += '...';
                        }
                        textSpan.textContent = message;
                    }
                }
            }

            // Check if the request is from a filter link
            if (isFilterSelection) {
                var $link = $(evt.detail.elt);
                var selectedText = $link.text().replace('✓', '').trim();

                // Find the parent filter group and its elements
                var $filterOption = $link.closest('.filter-option');
                var $filterOptions = $filterOption.closest('.filter-options');
                var filterId = $filterOptions.attr('id');
                var $filterTitle = $('.filter-collapsible[data-filter-id="' + filterId + '"]');
                var $filterTitleText = $filterTitle.find('.filter-title-text');
                var $icon = $filterTitle.find('.filter-toggle-icon');

                // Get the original filter name (before the colon if it exists)
                var originalTitle = $filterTitleText.text().split(':')[0].trim();

                // Check if this is a default value (first option or typical "All" values)
                var isDefaultValue = false;
                var isFirstOption = $filterOption.index() === 0;
                var lowerText = selectedText.toLowerCase();

                // Check if it's a default value
                if (isFirstOption ||
                    lowerText === 'wszystkie' ||
                    lowerText === 'wszyscy' ||
                    lowerText === 'wszystko' ||
                    lowerText === 'all' ||
                    lowerText === '-' ||
                    lowerText === '---' ||
                    lowerText === 'dowolny' ||
                    lowerText === 'dowolna' ||
                    lowerText === 'dowolne' ||
                    selectedText === '') {
                    isDefaultValue = true;
                }

                if (isDefaultValue) {
                    // For default value, remove the selection display and class
                    $filterTitleText.text(originalTitle);
                    $filterTitle.removeClass('has-selection');
                } else {
                    // Update the title with selected value
                    // selectedText to odkodowana etykieta filtra (np. nazwa
                    // jednostki) — wstawiamy ją wyłącznie jako tekst.
                    $filterTitleText.empty().append(
                        document.createTextNode(originalTitle + ': '),
                        $('<strong class="selected-filter-value"></strong>')
                            .text(selectedText)
                    );
                    // Add has-selection class for styling non-default selections
                    $filterTitle.addClass('has-selection');
                }

                // Collapse the filter
                $filterTitle.addClass('collapsed');
                $filterOptions.addClass('collapsed');
                $icon.text('▶');

                // Close panel if not pinned
                if (!isPinned) {
                    closeFilterPanel();
                }
            }

            // Check if the request is from reset button
            if (isFilterReset) {
                // Close panel if not pinned (after reset)
                if (!isPinned) {
                    closeFilterPanel();
                }
            }
        });

        // Note: Loading indicator hiding moved to htmx:afterSwap to ensure it stays visible
        // until content is actually displayed (fixes issue with slow network connections)

    }

    // Initialize on document ready
    $(document).ready(function () {
        grappelli.initSearchbar();
        // Removed grappelli.initFilter() as we're using custom filter panel
        $('.add-another').click(function (e) {
            e.preventDefault();
            showAddAnotherPopup(this);
        });
        $('.related-lookup').click(function (e) {
            e.preventDefault();
            showRelatedObjectLookupPopup(this);
        });

        // Initialize filter panel
        initFilterPanel();

        // Before HTMX swap - clone the current panel to prevent flickering
        document.body.addEventListener('htmx:beforeSwap', function (evt) {
            if (evt.detail.target && evt.detail.target.id === 'grp-content-container') {
                var $panel = $('#filter-panel');
                // If panel is currently active, clone it and keep it visible during swap
                if ($panel.length && $panel.hasClass('active')) {
                    // Clone the current panel (deep clone)
                    var $oldPanel = $panel.clone(true);

                    // Add transitioning class for styling
                    $oldPanel.addClass('filter-panel-transitioning');

                    // Higher z-index to stay on top during transition
                    $oldPanel.css('z-index', '10001');

                    // Change id to avoid duplicates
                    $oldPanel.attr('id', 'filter-panel-old');

                    // Append to body (outside swap target to prevent removal)
                    $('body').append($oldPanel);
                }
            }
        });

        // Handle HTMX completion - re-initialize filter panel and fade out old panel
        document.body.addEventListener('htmx:afterSwap', function (evt) {
            // Check if the swap was for the content container
            if (evt.detail.target && evt.detail.target.id === 'grp-content-container') {
                // Fade out and remove the old panel if it exists
                var $oldPanel = $('#filter-panel-old');
                if ($oldPanel.length) {
                    // Trigger fade out animation
                    $oldPanel.addClass('fade-out');

                    // Remove old panel after animation completes (300ms)
                    setTimeout(function() {
                        $oldPanel.remove();
                    }, 300);
                }

                // Re-initialize the filter panel after content swap
                setTimeout(function () {
                    initFilterPanel();

                    // Re-initialize Django admin actions for the new content
                    if (typeof window.Actions !== 'undefined') {
                        const actionsEls = document.querySelectorAll('tr input.action-select');
                        if (actionsEls.length > 0) {
                            window.Actions(actionsEls);
                        }
                    }

                    // Re-initialize DjangoQL if needed
                    if (typeof window.initDjangoQLSearch === 'function') {
                        window.initDjangoQLSearch();
                    }
                }, 50);
            }

            // Handle filter count updates - whoosh out zero-count items with conditional animation
            if (evt.detail.target && evt.detail.target.classList.contains('filter-count')) {
                var $countElement = $(evt.detail.target);
                var countText = $countElement.text().trim();
                var count = parseInt(countText, 10);

                // If count is 0, remove the item (with or without animation based on group size)
                if (count === 0) {
                    var $filterOption = $countElement.closest('.filter-option');
                    var $filterOptions = $filterOption.closest('.filter-options');

                    // Count total filter options in this group
                    var totalOptions = $filterOptions.find('.filter-option').length;
                    var useAnimation = totalOptions <= 15;

                    if (useAnimation) {
                        // Small group (≤15 items): use whoosh animation
                        $filterOption.addClass('whoosh-out');

                        // After animation completes (300ms), hide the element
                        setTimeout(function() {
                            $filterOption.addClass('hidden');

                            // Check if all options in this group are hidden
                            var $visibleOptions = $filterOptions.find('.filter-option:not(.hidden)');

                            // If no visible options remain, whoosh out the entire filter group
                            if ($visibleOptions.length === 0) {
                                var $filterGroup = $filterOption.closest('.filter-group');

                                // Whoosh out the filter group
                                $filterGroup.addClass('whoosh-out');

                                // After animation, hide it completely
                                setTimeout(function() {
                                    $filterGroup.addClass('hidden');
                                }, 400); // Match the group animation duration
                            }
                        }, 300); // Match the whoosh animation duration
                    } else {
                        // Large group (>15 items): hide immediately without animation
                        $filterOption.addClass('hidden');

                        // Check if all options in this group are hidden
                        var $visibleOptions = $filterOptions.find('.filter-option:not(.hidden)');

                        // If no visible options remain, hide the entire filter group immediately
                        if ($visibleOptions.length === 0) {
                            var $filterGroup = $filterOption.closest('.filter-group');
                            $filterGroup.addClass('hidden');
                        }
                    }
                }
            }
        });

        // Handle when filter options are expanded - check for empty groups
        document.body.addEventListener('htmx:afterSettle', function (evt) {
            // Hide loading indicator after settle (after swap animation completes)
            if (evt.detail.target && evt.detail.target.id === 'grp-content-container') {
                var loadingIndicator = document.getElementById('filter-loading-indicator');
                var loadingOverlay = document.getElementById('loading-overlay');

                if (loadingIndicator && loadingStartTime) {
                    var elapsedTime = Date.now() - loadingStartTime;
                    var remainingTime = Math.max(0, minLoadingTime - elapsedTime);

                    // If request was too fast, keep loading indicator visible for remaining time
                    if (remainingTime > 0) {
                        setTimeout(function() {
                            loadingIndicator.classList.remove('min-display-time');
                            loadingIndicator.classList.add('htmx-request-complete');
                            // Also hide the overlay
                            if (loadingOverlay) {
                                loadingOverlay.classList.remove('htmx-request');
                                loadingOverlay.classList.add('htmx-request-complete');
                            }
                            // Remove the indicator classes after fade out animation (300ms)
                            setTimeout(function() {
                                loadingIndicator.classList.remove('htmx-request');
                                loadingIndicator.classList.remove('htmx-request-complete');
                                if (loadingOverlay) {
                                    loadingOverlay.classList.remove('htmx-request-complete');
                                }
                            }, 300);
                        }, remainingTime);
                    } else {
                        // Request took long enough, hide immediately with fade out
                        loadingIndicator.classList.remove('min-display-time');
                        loadingIndicator.classList.add('htmx-request-complete');
                        // Also hide the overlay
                        if (loadingOverlay) {
                            loadingOverlay.classList.remove('htmx-request');
                            loadingOverlay.classList.add('htmx-request-complete');
                        }
                        setTimeout(function() {
                            loadingIndicator.classList.remove('htmx-request');
                            loadingIndicator.classList.remove('htmx-request-complete');
                            if (loadingOverlay) {
                                loadingOverlay.classList.remove('htmx-request-complete');
                            }
                        }, 300);
                    }

                    loadingStartTime = null;
                }
            }

            // Check if we're settling after loading filter counts
            if (evt.detail.elt && evt.detail.elt.classList.contains('filter-count')) {
                // Small delay to ensure all counts in the group are loaded
                setTimeout(function() {
                    var $filterGroup = $(evt.detail.elt).closest('.filter-group');
                    var $filterOptions = $filterGroup.find('.filter-options');

                    // Check if this filter group's options are expanded
                    if (!$filterOptions.hasClass('collapsed')) {
                        var $visibleOptions = $filterOptions.find('.filter-option:not(.hidden)');

                        // If all options are hidden, immediately whoosh out the group
                        if ($visibleOptions.length === 0 && !$filterGroup.hasClass('whoosh-out')) {
                            $filterGroup.addClass('whoosh-out');

                            setTimeout(function() {
                                $filterGroup.addClass('hidden');
                            }, 400); // Match animation duration
                        }
                    }
                }, 50); // Very short delay just to ensure counts are loaded
            }
        });

        // HTMX Error Handling
        // Track last failed request for retry functionality
        var lastFailedRequest = null;
        var errorToastTimeout = null;

        // Helper functions for error toast
        function showErrorToast(title, message) {
            var toast = document.getElementById('htmx-error-toast');
            if (!toast) return;

            document.getElementById('error-title').textContent = title;
            document.getElementById('error-details').textContent = message;
            toast.classList.remove('hidden');

            // Clear existing timeout
            if (errorToastTimeout) {
                clearTimeout(errorToastTimeout);
            }

            // Auto-hide after 8 seconds
            errorToastTimeout = setTimeout(function() {
                hideErrorToast();
            }, 8000);
        }

        function hideErrorToast() {
            var toast = document.getElementById('htmx-error-toast');
            if (toast) {
                toast.classList.add('hidden');
            }
            if (errorToastTimeout) {
                clearTimeout(errorToastTimeout);
                errorToastTimeout = null;
            }
        }

        function hideLoadingIndicators() {
            var loadingIndicator = document.getElementById('filter-loading-indicator');
            var loadingOverlay = document.getElementById('loading-overlay');

            if (loadingIndicator) {
                loadingIndicator.classList.remove('htmx-request');
                loadingIndicator.classList.remove('min-display-time');
                loadingIndicator.classList.remove('htmx-request-complete');
            }
            if (loadingOverlay) {
                loadingOverlay.classList.remove('htmx-request');
                loadingOverlay.classList.remove('htmx-request-complete');
            }
            loadingStartTime = null;
        }

        // Listen for HTTP response errors (404, 500, etc.)
        document.body.addEventListener('htmx:responseError', function(evt) {
            lastFailedRequest = evt.detail;
            var status = evt.detail.xhr ? evt.detail.xhr.status : 0;
            var title = 'Błąd serwera';
            var message = 'Wystąpił błąd podczas ładowania danych.';

            switch (status) {
                case 403:
                    title = 'Brak uprawnień';
                    message = 'Nie masz uprawnień do wykonania tej operacji.';
                    break;
                case 404:
                    title = 'Nie znaleziono';
                    message = 'Żądany zasób nie został znaleziony.';
                    break;
                case 500:
                case 502:
                case 503:
                    title = 'Błąd serwera';
                    message = 'Serwer napotkał problem. Spróbuj ponownie za chwilę.';
                    break;
                default:
                    title = 'Błąd ładowania';
                    message = `Serwer zwrócił błąd (kod ${status}). Spróbuj odświeżyć stronę.`;
            }

            showErrorToast(title, message);
            hideLoadingIndicators();
        });

        // Listen for network errors (no connection, timeout, etc.)
        document.body.addEventListener('htmx:sendError', function(evt) {
            lastFailedRequest = evt.detail;
            showErrorToast(
                'Błąd połączenia',
                'Nie można połączyć się z serwerem. Sprawdź połączenie internetowe.'
            );
            hideLoadingIndicators();
        });

        // Listen for request timeouts
        document.body.addEventListener('htmx:timeout', function(evt) {
            lastFailedRequest = evt.detail;
            showErrorToast(
                'Przekroczono czas oczekiwania',
                'Serwer nie odpowiedział w wyznaczonym czasie. Spróbuj ponownie.'
            );
            hideLoadingIndicators();
        });

        // Retry button click handler
        var retryBtn = document.getElementById('error-retry-btn');
        if (retryBtn) {
            retryBtn.addEventListener('click', function() {
                hideErrorToast();
                if (lastFailedRequest && lastFailedRequest.elt) {
                    // Retry the last failed request by triggering HTMX again
                    htmx.trigger(lastFailedRequest.elt, 'click');
                } else {
                    // Fallback: reload the entire page
                    window.location.reload();
                }
            });
        }

        // Close button click handler
        var closeBtn = document.getElementById('error-close-btn');
        if (closeBtn) {
            closeBtn.addEventListener('click', function() {
                hideErrorToast();
            });
        }
    });
})(); // Self-executing function without jQuery parameter
