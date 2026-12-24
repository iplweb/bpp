/**
 * Optymalizacja ewaluacji, strona główna: postęp przeliczania (htmx, co 5 s),
 * odblokowanie przycisków po przeliczeniu, wyzwalanie flush przy zawieszonym
 * denormie oraz komunikaty data-disabled-alert. Dawniej skrypt inline.
 *
 * Konfiguracja z atrybutów data-* elementu #denorm-progress-container:
 * data-url-postepu, data-url-flush, data-csrf-token, data-unpinning-running
 * oraz teksty potwierdzeń data-potwierdzenie-* (ustawiane na przyciskach
 * jako data-confirm po zakończeniu przeliczania).
 */
(function() {
    const container = document.getElementById('denorm-progress-container');
    if (!container) return;
    const konf = container.dataset;
    const baseUrl = konf.urlPostepu;
    const flushUrl = konf.urlFlush;
    const csrfToken = konf.csrfToken;

    // Zmienne do sledzenia "zawieszonego" denorm
    let lastDirtyCount = null;
    let stuckSince = null;
    let lastFlushTriggered = null;
    let lastUnpinningRunning = konf.unpinningRunning === 'true';

    // Funkcja aktywujaca przyciski (tylko jezeli oba warunki sa spelnione)
    function enableButtons() {
        // Przycisk "Policz cala ewaluacje"
        const bulkOptButton = document.getElementById('bulk-optimization-btn');
        if (bulkOptButton) {
            bulkOptButton.classList.remove('disabled');
            bulkOptButton.removeAttribute('disabled');
            bulkOptButton.removeAttribute('data-disabled-alert');
            bulkOptButton.setAttribute('data-confirm', konf.potwierdzenieBulk);
        }

        // Przycisk "Analiza capacity"
        const capacityAnalysisBtn = document.getElementById('capacity-analysis-btn');
        if (capacityAnalysisBtn) {
            capacityAnalysisBtn.classList.remove('disabled');
            capacityAnalysisBtn.removeAttribute('data-disabled-alert');
        }

        // Przycisk "Optymalizuj przed"
        const optymalizujPrzedBtn = document.getElementById('optymalizuj-przed-btn');
        if (optymalizujPrzedBtn) {
            optymalizujPrzedBtn.classList.remove('disabled');
            optymalizujPrzedBtn.removeAttribute('data-disabled-alert');
        }

        // Przycisk "Zamiany dyscyplin"
        const disciplineSwapBtn = document.getElementById('discipline-swap-btn');
        if (disciplineSwapBtn) {
            disciplineSwapBtn.classList.remove('disabled');
            disciplineSwapBtn.removeAttribute('data-disabled-alert');
        }

        // Przycisk "Optymalizuj, odpinajac sloty"
        const optimizeUnpinBtn = document.getElementById('optimize-unpin-btn');
        if (optimizeUnpinBtn) {
            optimizeUnpinBtn.classList.remove('disabled');
            optimizeUnpinBtn.removeAttribute('data-disabled-alert');
            optimizeUnpinBtn.setAttribute('data-confirm', konf.potwierdzenieOdpinanie);
        }

        // Przyciski "Resetuj przypięcia" (per-dyscyplina i wszystkie)
        const resetPinsBtns = document.querySelectorAll('.reset-pins-btn');
        resetPinsBtns.forEach(function(btn) {
            btn.classList.remove('disabled');
            btn.removeAttribute('data-disabled-alert');
            // Przywróć potwierdzenie (inne dla „wszystkich” i per-dyscyplina)
            if (btn.id === 'reset-all-pins-btn') {
                btn.setAttribute('data-confirm', konf.potwierdzenieResetWszystkie);
            } else {
                // Dla przycisków per-dyscyplina - potrzebujemy pobrać nazwę dyscypliny z kontekstu
                // Użyjemy prostszego komunikatu bez nazwy dyscypliny
                btn.setAttribute('data-confirm', konf.potwierdzenieResetDyscyplina);
            }
        });

        // Ukryj callout o analizie unpinning
        const unpinningCallout = document.getElementById('unpinning-analysis-callout');
        if (unpinningCallout) {
            unpinningCallout.style.display = 'none';
        }
    }

    // Po kazdym zaladowaniu, zachowaj initial_count i sprawdz czy aktywowac przyciski
    document.addEventListener('htmx:afterSwap', function(evt) {
        if (evt.detail.target.id !== 'denorm-progress-container') return;

        // Sprawdz czy mamy data-dirty-count i data-unpinning-running w odpowiedzi
        const innerDiv = container.querySelector('div[data-dirty-count]');
        const dirtyAttr = innerDiv ? innerDiv.getAttribute('data-dirty-count') : null;
        const unpinningRunningAttr = innerDiv ? innerDiv.getAttribute('data-unpinning-running') : null;
        const initialAttr = container.getAttribute('data-initial-count');

        const currentDirty = dirtyAttr ? parseInt(dirtyAttr) : 0;
        const unpinningRunning = unpinningRunningAttr === 'true';

        // Jesli nie mamy jeszcze initial i mamy dirty > 0, ustaw initial
        if ((!initialAttr || initialAttr === '') && currentDirty > 0) {
            container.setAttribute('data-initial-count', dirtyAttr);
        }

        // Zaktualizuj URL dla nastepnych requestow
        const initial = container.getAttribute('data-initial-count');
        if (initial && initial !== '') {
            container.setAttribute('hx-get', baseUrl + '?initial=' + initial);
        }

        // Aktywuj przyciski tylko jezeli:
        // 1. dirty_count == 0 (denorm zakonczony)
        // 2. unpinning_analysis_running == false (analiza zakonczona)
        if (currentDirty === 0 && !unpinningRunning) {
            enableButtons();
            // Reset zmiennych sledzenia
            lastDirtyCount = null;
            stuckSince = null;
        }

        // Jesli analiza unpinning wlasnie sie zakonczyla, odswiez strone
        if (lastUnpinningRunning && !unpinningRunning) {
            // Analiza sie zakonczyla - odswiez strone zeby zaktualizowac UI
            window.location.reload();
        }
        lastUnpinningRunning = unpinningRunning;

        // Wykrywanie "zawieszonego" denorm i automatyczne wyzwalanie flush
        if (currentDirty > 0) {
            const now = Date.now();

            // Sprawdz czy liczba sie nie zmienila (denorm zawieszony)
            if (lastDirtyCount !== null && currentDirty === lastDirtyCount) {
                // Liczba nie zmienila sie od ostatniego sprawdzenia
                if (stuckSince === null) {
                    stuckSince = now;
                } else if (now - stuckSince >= 15000) {
                    // Zawieszony przez 15+ sekund
                    // Sprawdz czy mozemy wywolac flush (30s cooldown)
                    if (lastFlushTriggered === null || now - lastFlushTriggered >= 30000) {
                        // Wywolaj flush
                        console.log('Denorm zawieszony - wywoluje flush_via_queue');
                        fetch(flushUrl, {
                            method: "POST",
                            headers: {
                                "X-CSRFToken": csrfToken
                            }
                        });
                        lastFlushTriggered = now;
                        stuckSince = null; // Reset timera zawieszenia
                    }
                }
            } else {
                // Liczba sie zmienila - reset timera zawieszenia
                stuckSince = null;
            }

            lastDirtyCount = currentDirty;
        } else {
            // Reset gdy nie ma dirty instances
            lastDirtyCount = null;
            stuckSince = null;
        }
    });
})();

// Event delegation handler for data-disabled-alert
// (data-confirm is handled globally by event-handlers.js)
document.addEventListener('click', function(e) {
    // Handle disabled alert
    var disabledElem = e.target.closest('[data-disabled-alert]');
    if (disabledElem) {
        e.preventDefault();
        alert(disabledElem.dataset.disabledAlert);
        return false;
    }
});
