/**
 * Przeglądarka ewaluacji: automatyczne wysyłanie filtrów (htmx), nagłówek
 * CSRF dla żądań htmx, aria-busy podczas ładowania oraz obsługa modala
 * przeliczania. Dawniej skrypt inline.
 */
document.addEventListener('DOMContentLoaded', function() {
    // Auto-submit przy zmianie filtrów
    var autoSubmitElements = document.querySelectorAll('.auto-submit-filter');
    autoSubmitElements.forEach(function(element) {
        if (element.tagName === 'SELECT') {
            // Dla selectów: submit na change
            element.addEventListener('change', function() {
                htmx.trigger(document.getElementById('filter-form'), 'submit');
            });
        } else if (element.type === 'number') {
            // Dla inputów numerycznych: submit na blur (opuszczenie pola)
            element.addEventListener('blur', function() {
                htmx.trigger(document.getElementById('filter-form'), 'submit');
            });
            // Oraz na Enter
            element.addEventListener('keypress', function(e) {
                if (e.key === 'Enter') {
                    e.preventDefault();
                    htmx.trigger(document.getElementById('filter-form'), 'submit');
                }
            });
        }
    });
});

// Konfiguracja CSRF dla HTMX
document.body.addEventListener('htmx:configRequest', function(evt) {
    var csrfInput = document.querySelector('[name=csrfmiddlewaretoken]');
    if (csrfInput) {
        evt.detail.headers['X-CSRFToken'] = csrfInput.value;
    }
});

// Obsługa aria-busy dla dostępności podczas ładowania HTMX
document.body.addEventListener('htmx:beforeRequest', function(evt) {
    var target = evt.detail.target;
    if (target && target.hasAttribute('aria-busy')) {
        target.setAttribute('aria-busy', 'true');
    }
});

document.body.addEventListener('htmx:afterSwap', function(evt) {
    var target = evt.detail.target;
    if (target && target.hasAttribute('aria-busy')) {
        target.setAttribute('aria-busy', 'false');
    }
});

// Obsługa zakończenia przeliczania
document.body.addEventListener('htmx:afterSettle', function(evt) {
    if (evt.detail.target.id === 'recalc-modal-content') {
        var modal = document.getElementById('recalc-modal');
        var content = evt.detail.target;
        var completeMarker = content.querySelector('[data-recalc-complete="true"]');

        if (completeMarker) {
            // Zamknij modal po 1.5s i odśwież dane
            setTimeout(function() {
                if (typeof $ !== 'undefined') {
                    $('#recalc-modal').foundation('close');
                } else {
                    modal.style.display = 'none';
                    modal.setAttribute('aria-hidden', 'true');
                }
                htmx.trigger(document.body, 'recalcComplete');
            }, 1500);
        }
    }
});

// Reset modala po zamknięciu (przywróć throbber dla następnego użycia)
$(document).on('closed.zf.reveal', '#recalc-modal', function() {
    var defaultContent = '<div class="callout secondary modal-loading">' +
        '<span class="fi-loop" aria-hidden="true"></span>' +
        '<p>Przygotowywanie...</p>' +
        '</div>';
    // xss-ok: stały znacznik z kodu, bez danych
    $('#recalc-modal-content').html(defaultContent);
});
