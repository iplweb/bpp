/*
 * Okno globalnego wyszukiwania (templates/global_search_modal.html).
 */
(function() {
    var searchTimer = null;
    var currentRequest = null;
    var selectedIndex = -1;
    var searchResults = [];
    var lastSearchTerm = '';  // Store the last search term used

    // Blokada przewijania strony pod oknem. Celowo `overflow: hidden` na
    // <html> (top_bar.scss), a nie `position: fixed` na <body>: ta druga
    // wersja lamie `position: sticky` paska i breadcrumbs, wiec skacza.
    // Przy klasycznym pasku przewijania rezerwujemy jego miejsce, zeby
    // tresc nie przesunela sie w poziomie, gdy pasek zniknie.
    function lockPageScroll() {
        var root = document.documentElement;
        var scrollbarWidth = window.innerWidth - root.clientWidth;
        root.classList.toggle('global-search-scrollbar-gutter', scrollbarWidth > 0);
        root.classList.add('global-search-open');
    }

    function unlockPageScroll() {
        document.documentElement.classList.remove(
            'global-search-open', 'global-search-scrollbar-gutter'
        );
    }

    // Stan "trwa wyszukiwanie". Poprzednie wyniki ZOSTAJA na ekranie
    // (przygaszone, pasek postepu w polu - top_bar.scss), az nowe podmienia
    // je w jednym kroku. Zastepowanie listy napisem "Wyszukiwanie..."
    // zapadalo okno do pustego rozmiaru przy kazdym znaku.
    function setSearchLoading(isLoading) {
        document.querySelector('.global-search-container')
            .classList.toggle('is-loading', isLoading);
        document.getElementById('globalSearchResults')
            .setAttribute('aria-busy', isLoading ? 'true' : 'false');
    }

    var heightAnimation = null;

    // Podmienia zawartosc listy wynikow i plynnie przeprowadza okno ze
    // starej wysokosci do nowej - bez tego okno przeskakuje do nowego
    // rozmiaru w jednej klatce. Web Animations API zamiast `transition`,
    // bo samo sprzata: po zakonczeniu wysokosc wraca do `auto` i nie
    // zostaje nasluch ani zablokowana wartosc.
    function animateHeightAroundSwap(renderNewContent) {
        var box = document.querySelector('.global-search-container');
        var reduceMotion = window.matchMedia
            && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

        // Pomiar PRZED anulowaniem poprzedniej animacji: przy szybkim
        // pisaniu ruch startuje z biezacej wysokosci, a nie od nowa.
        var before = box.getBoundingClientRect().height;

        if (heightAnimation) {
            heightAnimation.cancel();
            heightAnimation = null;
        }

        renderNewContent();

        if (reduceMotion || typeof box.animate !== 'function') {
            return;
        }

        var after = box.getBoundingClientRect().height;
        if (Math.abs(after - before) < 4) {
            return;
        }

        // Na czas ruchu przycinamy tresc, ktora chwilowo nie miesci sie
        // w kurczacym sie oknie.
        box.style.overflow = 'hidden';
        // Krzywa opisuje postep animacji w czasie, wiec hamowanie na
        // koncu dziala tak samo przy powiekszaniu i przy zmniejszaniu
        // okna. Mocniejsze wytracanie predkosci niz zwykle `ease-out`.
        heightAnimation = box.animate(
            [{height: before + 'px'}, {height: after + 'px'}],
            {duration: 260, easing: 'cubic-bezier(0.22, 1, 0.36, 1)'}
        );

        var cleanup = function() {
            box.style.overflow = '';
            heightAnimation = null;
        };
        heightAnimation.addEventListener('finish', cleanup);
        heightAnimation.addEventListener('cancel', cleanup);
    }

    // Open search modal with dynamic positioning
    window.openGlobalSearch = function(event, isKeyboard) {
        var modal = document.getElementById('globalSearchModal');
        var input = document.getElementById('globalSearchInput');
        var container = document.querySelector('.global-search-container');

        lockPageScroll();

        // Remove previous animation classes
        container.classList.remove('animating-out');

        // Find the search button - try multiple selectors
        var searchButton = null;

        // If clicked from menu, use the event target
        if (event && event.target) {
            var target = event.target;
            // Walk up to find the anchor element
            while (target && target.tagName !== 'A' && target.parentElement) {
                target = target.parentElement;
            }
            if (target && target.tagName === 'A') {
                searchButton = target;
            }
        }

        // Fallback: find the "szukaj" menu item
        if (!searchButton) {
            var searchMenuItems = document.querySelectorAll('.dropdown.menu a');
            for (var i = 0; i < searchMenuItems.length; i++) {
                if (searchMenuItems[i].textContent.includes('szukaj')) {
                    searchButton = searchMenuItems[i];
                    break;
                }
            }
        }

        // Calculate modal position (centered on screen)
        var containerWidth = Math.min(window.innerWidth * 0.85, 1200);
        var containerHeight = Math.min(window.innerHeight * 0.85, 700);
        var left = (window.innerWidth - containerWidth) / 2;
        var top = (window.innerHeight - containerHeight) / 2;

        // Ensure container stays within viewport
        var padding = 20;
        if (left < padding) left = padding;
        if (left + containerWidth > window.innerWidth - padding) {
            left = window.innerWidth - containerWidth - padding;
        }
        if (top < padding) top = padding;
        if (top + containerHeight > window.innerHeight - padding) {
            top = window.innerHeight - containerHeight - padding;
        }

        // Apply position
        container.style.left = left + 'px';
        container.style.top = top + 'px';

        // Calculate transform origin based on search button position
        var transformOriginX = '50%';
        var transformOriginY = '50%';

        if (searchButton) {
            var buttonRect = searchButton.getBoundingClientRect();
            var buttonCenterX = buttonRect.left + buttonRect.width / 2;
            var buttonCenterY = buttonRect.top + buttonRect.height / 2;

            // Calculate transform origin relative to modal position
            // This makes the modal appear to expand from the button
            transformOriginX = (buttonCenterX - left) + 'px';
            transformOriginY = (buttonCenterY - top) + 'px';
        } else if (isKeyboard) {
            // For keyboard shortcut, use top-left as origin
            transformOriginX = '10%';
            transformOriginY = '10%';
        }

        // Set transform origin for animation
        container.style.transformOrigin = transformOriginX + ' ' + transformOriginY;

        // Show modal with animation
        modal.classList.add('show');
        modal.setAttribute('aria-hidden', 'false');

        // Show help text initially
        var helpHtml = '<div id="globalSearchHelp" class="global-search-help">' +
            '<h3>Jak wyszukiwać?</h3>' +
            '<ul>' +
            '<li>' +
            '<span class="help-icon">1</span>' +
            '<strong>Wyszukiwanie od początku wyrazu:</strong>' +
            '<span class="example">' +
            'Wyraz <code>preane</code> znajdzie "preanestetyczny", ale <code>anestetyczny</code> nie znajdzie ' +
            'tego słowa (wyszukiwanie patrzy tylko na początek wyrazów)' +
            '</span>' +
            '</li>' +
            '<li>' +
            '<span class="help-icon">-</span>' +
            '<strong>Wykluczanie słów (znak minus):</strong>' +
            '<span class="example">' +
            'Poprzedzenie wyrazu znakiem <code>-</code> znajdzie wszystkie tytuły NIE zawierające danego słowa, ' +
            'np. <code>-onkologia</code> znajdzie prace bez słowa "onkologia"' +
            '</span>' +
            '</li>' +
            '<li>' +
            '<span class="help-icon">"</span>' +
            '<strong>Wyszukiwanie całych fraz (cudzysłów):</strong>' +
            '<span class="example">' +
            'Cudzysłów powoduje szukanie całych ciągów znaków w tej samej kolejności. ' +
            'Np. <code>"Uniwersytet Medyczny"</code> wyszuka tylko prace z dokładnie tą nazwą, ' +
            'podczas gdy wpisanie bez cudzysłowu może znaleźć "Medyczny Uniwersytet"' +
            '</span>' +
            '</li>' +
            '<li>' +
            '<span class="help-icon">↕</span>' +
            '<strong>Nawigacja klawiaturą:</strong>' +
            '<span class="example">' +
            'Użyj <code>/</code> aby otworzyć wyszukiwanie, strzałek <code>↑</code> <code>↓</code> ' +
            'do nawigacji po wynikach, <code>ENTER</code> aby przejść do wybranej pozycji, ' +
            'lub <code>ESC</code> aby zamknąć okno' +
            '</span>' +
            '</li>' +
            '</ul>' +
            '</div>';
        // xss-ok: helpHtml to stały tekst pomocy złożony w tym pliku
        document.getElementById('globalSearchResults').innerHTML = helpHtml;
        setSearchLoading(false);
        selectedIndex = -1;
        searchResults = [];

        // Don't clear input immediately - wait for user interaction
        // This prevents issues with highlighting
        setTimeout(function() {
            input.focus();
            input.select(); // Select all text instead of clearing
        }, 100);
    };

    // Close search modal
    window.closeGlobalSearch = function() {
        var modal = document.getElementById('globalSearchModal');
        var container = document.querySelector('.global-search-container');

        // Zamkniecie juz zamknietego (lub wlasnie gasnacego) okna nic nie robi.
        if (!modal.classList.contains('show')) {
            return;
        }

        // Okno zwija sie, a szklo gasnie w tej samej klatce i przez ten
        // sam czas (top_bar.scss), bez timerow w JS: stan "ukryte" to
        // po prostu brak klasy `show`. Klasa `animating-out` zostaje do
        // nastepnego otwarcia i trzyma okno zwiniete.
        container.classList.add('animating-out');
        modal.classList.remove('show');
        modal.setAttribute('aria-hidden', 'true');
        unlockPageScroll();

        // Cancel any pending request
        if (currentRequest) {
            currentRequest.abort();
            currentRequest = null;
        }
    };

    // Perform search
    function performSearch(query) {
        if (query.length < 3) {
            // Show help text when query is empty or too short
            var helpHtml = '<div id="globalSearchHelp" class="global-search-help">' +
                '<h3>Jak wyszukiwać?</h3>' +
                '<ul>' +
                '<li>' +
                '<span class="help-icon">1</span>' +
                '<strong>Wyszukiwanie od początku wyrazu:</strong>' +
                '<span class="example">' +
                'Wyraz <code>preane</code> znajdzie "preanestetyczny", ale <code>anestetyczny</code> nie znajdzie ' +
                'tego słowa (wyszukiwanie patrzy tylko na początek wyrazów)' +
                '</span>' +
                '</li>' +
                '<li>' +
                '<span class="help-icon">-</span>' +
                '<strong>Wykluczanie słów (znak minus):</strong>' +
                '<span class="example">' +
                'Poprzedzenie wyrazu znakiem <code>-</code> znajdzie wszystkie tytuły NIE zawierające danego słowa, ' +
                'np. <code>-onkologia</code> znajdzie prace bez słowa "onkologia"' +
                '</span>' +
                '</li>' +
                '<li>' +
                '<span class="help-icon">"</span>' +
                '<strong>Wyszukiwanie całych fraz (cudzysłów):</strong>' +
                '<span class="example">' +
                'Cudzysłów powoduje szukanie całych ciągów znaków w tej samej kolejności. ' +
                'Np. <code>"Uniwersytet Medyczny"</code> wyszuka tylko prace z dokładnie tą nazwą, ' +
                'podczas gdy wpisanie bez cudzysłowu może znaleźć "Medyczny Uniwersytet"' +
                '</span>' +
                '</li>' +
                '<li>' +
                '<span class="help-icon">↕</span>' +
                '<strong>Nawigacja klawiaturą:</strong>' +
                '<span class="example">' +
                'Użyj <code>/</code> aby otworzyć wyszukiwanie, strzałek <code>↑</code> <code>↓</code> ' +
                'do nawigacji po wynikach, <code>ENTER</code> aby przejść do wybranej pozycji, ' +
                'lub <code>ESC</code> aby zamknąć okno' +
                '</span>' +
                '</li>' +
                '</ul>' +
                '</div>';

            animateHeightAroundSwap(function() {
                if (query.length === 0) {
                    // xss-ok: helpHtml to stały tekst pomocy złożony w tym pliku
                    document.getElementById('globalSearchResults').innerHTML = helpHtml;
                } else {
                    document.getElementById('globalSearchResults').innerHTML =
                        '<div class="global-search-no-results">Wpisz minimum 3 znaki</div>';
                }
            });
            // Spozniona odpowiedz na dluzsze zapytanie nie moze nadpisac
            // tego, co wlasnie pokazalismy.
            if (currentRequest) {
                currentRequest.abort();
                currentRequest = null;
            }
            setSearchLoading(false);
            lastSearchTerm = '';
            return;
        }

        // Store the search term
        lastSearchTerm = query;

        // Cancel previous request if exists
        if (currentRequest) {
            currentRequest.abort();
            currentRequest = null;
        }

        setSearchLoading(true);

        // Store search term in closure for this specific request
        var searchTermForThisRequest = query;

        // Make AJAX request - no highlighting in dataFilter
        currentRequest = $.ajax({
            url: '/bpp/navigation-autocomplete/',
            data: { q: query },
            dataType: 'json',
            success: function(data) {
                // Wyniki od razu z podswietleniem, jedna podmiana DOM.
                // Podswietlanie po fakcie przebudowywalo kazda pozycje
                // z mignieciem krycia chwile po pojawieniu sie listy.
                displayResults(data.results || [], searchTermForThisRequest);
                currentRequest = null;
            },
            error: function(xhr) {
                // Przy 'abort' juz leci nowsze zapytanie - stan ladowania
                // zostaje.
                if (xhr.statusText !== 'abort') {
                    setSearchLoading(false);
                    animateHeightAroundSwap(function() {
                        document.getElementById('globalSearchResults').innerHTML =
                            '<div class="global-search-no-results">Błąd podczas wyszukiwania</div>';
                    });
                }
                currentRequest = null;
            }
        });
    }


    // Display results with the search terms already highlighted
    function displayResults(results, searchTerm) {
        var resultsContainer = document.getElementById('globalSearchResults');
        setSearchLoading(false);
        searchResults = [];

        if (!results || results.length === 0) {
            animateHeightAroundSwap(function() {
                resultsContainer.innerHTML =
                    '<div class="global-search-no-results">Brak wyników</div>';
            });
            return;
        }

        // Wyniki budujemy w DOM. Etykieta pozycji przychodzi jako HTML
        // (serwer escapuje nazwy, opisy publikacji przechodzą przez nh3),
        // a podświetlenie trafia WYŁĄCZNIE w węzły tekstowe — fraza nie
        // trafi w znacznik ani w encję typu &amp; (moduł
        // podswietlanie-tekstu.js).
        var fragment = document.createDocumentFragment();
        results.forEach(function(group) {
            if (group.children && group.children.length > 0) {
                var groupText = (group.text || '').toLowerCase();
                var ikona = '';

                // Map Polish category names to Foundation Icons
                if (groupText.includes('jednostk')) {
                    ikona = 'fi-home';
                } else if (groupText.includes('autor')) {
                    ikona = 'fi-torso';
                } else if (groupText.includes('źródł') || groupText.includes('zrodl')) {
                    ikona = 'fi-book';
                } else if (groupText.includes('rekord')) {
                    ikona = 'fi-page';
                }

                var grupa = document.createElement('div');
                grupa.className = 'search-result-group';
                var tytul = document.createElement('div');
                tytul.className = 'search-result-group-title';
                if (ikona) {
                    var i = document.createElement('i');
                    i.className = ikona;
                    tytul.appendChild(i);
                }
                tytul.appendChild(document.createTextNode(group.text || ''));
                grupa.appendChild(tytul);

                group.children.forEach(function(item) {
                    var index = searchResults.length;
                    searchResults.push(item);

                    var pozycja = document.createElement('div');
                    pozycja.className = 'search-result-item';
                    pozycja.setAttribute('data-index', String(index));
                    pozycja.setAttribute('data-id', String(item.id));
                    pozycja.appendChild(etykietaZPodswietleniem(
                        item.text || '', searchTerm));
                    grupa.appendChild(pozycja);
                });

                fragment.appendChild(grupa);
            }
        });

        animateHeightAroundSwap(function() {
            resultsContainer.textContent = '';
            resultsContainer.appendChild(fragment);
        });
        selectedIndex = -1;

        // Add click handlers to results
        $('.search-result-item').on('click', function() {
            var itemId = $(this).data('id');
            navigateToResult(itemId);
        });
    }

    // Etykieta (HTML z serwera) jako węzły DOM, z każdym słowem frazy
    // (3+ znaki) owiniętym w kolorowy <span> — tylko w węzłach tekstowych.
    function etykietaZPodswietleniem(etykieta, searchTerm) {
        var szablon = document.createElement('template');
        // xss-ok: etykiety escapuje serwer (navigation.py), opisy po nh3
        szablon.innerHTML = etykieta;
        var tresc = szablon.content;

        var words = (searchTerm || '').trim().split(/\s+/).filter(function(word) {
            // Only highlight words longer than 2 characters
            return word.length > 2;
        });

        // Bez powtórzeń — to samo słowo podświetlamy jeden raz.
        var uniqueWords = [];
        var wordSet = {};
        words.forEach(function(word) {
            var lowerWord = word.toLowerCase();
            if (!wordSet[lowerWord]) {
                wordSet[lowerWord] = true;
                uniqueWords.push(word);
            }
        });

        uniqueWords.forEach(function(word, wordIndex) {
            var colorClass = 'search-highlight-' + ((wordIndex % 5) + 1);
            window.bppPodswietlanie.podswietl(tresc, word, colorClass, 'span');
        });

        return tresc;
    }


    // Navigate to selected result
    function navigateToResult(itemId) {
        if (itemId) {
            // Restore scrolling before navigation
            unlockPageScroll();

            location.href = '/global-nav-redir/' + itemId + '/?source=user';
        }
    }

    // Update selected item visual state with auto-scroll
    function updateSelection() {
        $('.search-result-item').removeClass('selected');
        if (selectedIndex >= 0 && selectedIndex < searchResults.length) {
            var $selectedItem = $('.search-result-item[data-index="' + selectedIndex + '"]');
            $selectedItem.addClass('selected');

            // Auto-scroll to keep selected item visible
            var container = $('#globalSearchResults')[0];
            var item = $selectedItem[0];

            if (item && container) {
                var itemTop = item.offsetTop - container.offsetTop;
                var itemBottom = itemTop + item.offsetHeight;
                var containerHeight = container.clientHeight;
                var scrollTop = container.scrollTop;

                if (itemTop < scrollTop) {
                    // Item is above visible area
                    container.scrollTop = itemTop - 10;
                } else if (itemBottom > scrollTop + containerHeight) {
                    // Item is below visible area
                    container.scrollTop = itemBottom - containerHeight + 10;
                }
            }
        }
    }

    // Input handler with debouncing
    $('#globalSearchInput').on('input', function() {
        var query = $(this).val();

        // Clear previous timer
        if (searchTimer) {
            clearTimeout(searchTimer);
        }

        // Set new timer
        searchTimer = setTimeout(function() {
            performSearch(query);
        }, 300);
    });

    // Keyboard navigation
    $('#globalSearchInput').on('keydown', function(e) {
        if (e.key === 'Escape') {
            closeGlobalSearch();
            return;
        }

        if (e.key === 'ArrowDown') {
            e.preventDefault();
            if (selectedIndex < searchResults.length - 1) {
                selectedIndex++;
                updateSelection();
            }
        } else if (e.key === 'ArrowUp') {
            e.preventDefault();
            if (selectedIndex > 0) {
                selectedIndex--;
                updateSelection();
            }
        } else if (e.key === 'Enter') {
            e.preventDefault();
            if (selectedIndex >= 0 && searchResults[selectedIndex]) {
                navigateToResult(searchResults[selectedIndex].id);
            } else if (searchResults.length > 0) {
                // Select first result if none selected
                navigateToResult(searchResults[0].id);
            }
        }
    });

    // Close on click outside
    $('#globalSearchModal').on('click', function(e) {
        if (e.target === this) {
            closeGlobalSearch();
        }
    });

    // Prevent wheel scrolling on the modal background and scroll bleed
    $('#globalSearchModal').on('wheel mousewheel DOMMouseScroll', function(e) {
        var target = $(e.target);
        var resultsContainer = $('#globalSearchResults');

        // Check if scrolling inside results container
        if (target.closest('#globalSearchResults').length > 0) {
            var container = resultsContainer[0];

            // If container can scroll
            if (container.scrollHeight > container.clientHeight) {
                var scrollTop = container.scrollTop;
                var scrollHeight = container.scrollHeight;
                var clientHeight = container.clientHeight;
                var deltaY = e.originalEvent.deltaY || e.originalEvent.wheelDelta * -1 || e.originalEvent.detail;

                // Check if at boundaries
                var isAtTop = scrollTop === 0 && deltaY < 0;
                var isAtBottom = scrollTop + clientHeight >= scrollHeight - 1 && deltaY > 0;

                // Prevent scroll if at boundaries
                if (isAtTop || isAtBottom) {
                    e.preventDefault();
                    e.stopPropagation();
                    return false;
                }

                // Allow scrolling within container
                e.stopPropagation();
                return true;
            }
        }

        // Prevent all scrolling outside results container
        e.preventDefault();
        e.stopPropagation();
        return false;
    });

    // Close on ESC key anywhere
    $(document).on('keydown', function(e) {
        if (e.key === 'Escape' && $('#globalSearchModal').hasClass('show')) {
            closeGlobalSearch();
        }
    });

    // Open search with "/" key shortcut
    $(document).on('keydown', function(e) {
        // Don't trigger if user is typing in an input/textarea
        if ($(e.target).is('input, textarea, select')) {
            return;
        }

        // Check for "/" key (forward slash)
        if (e.key === '/' && !$('#globalSearchModal').hasClass('show')) {
            e.preventDefault();
            openGlobalSearch(null, true); // Pass true to indicate keyboard trigger
        }
    });
})();
