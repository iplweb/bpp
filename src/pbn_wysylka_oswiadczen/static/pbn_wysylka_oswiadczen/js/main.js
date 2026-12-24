/*
 * Wysyłka oświadczeń do PBN — panel statusu zadania.
 * Przeniesione ze skryptu inline (CSP bez 'unsafe-inline'). Adres częściowego
 * widoku statusu w data-status-url elementu #task-status-panel.
 */
var statusPollingInterval = null;

function refreshStatusPanel() {
    htmx.ajax('GET', document.getElementById('task-status-panel').dataset.statusUrl, {target: '#task-status-panel', swap: 'innerHTML'});
}

function startStatusPolling() {
    // Refresh immediately
    refreshStatusPanel();

    // Clear any existing interval
    if (statusPollingInterval) {
        clearInterval(statusPollingInterval);
    }

    // Start polling every 3 seconds
    statusPollingInterval = setInterval(function() {
        // Only poll if there's a running or pending task
        if (document.querySelector('.task-running')) {
            refreshStatusPanel();
        } else {
            // Task finished, stop polling
            clearInterval(statusPollingInterval);
            statusPollingInterval = null;
        }
    }, 3000);
}

function handleStartResponse(event) {
    var errorContainer = document.getElementById('start-error');
    var errorMessage = document.getElementById('start-error-message');

    try {
        var response = JSON.parse(event.detail.xhr.response);
        if (response.success) {
            // Hide any previous error
            errorContainer.style.display = 'none';
            // Start polling
            startStatusPolling();
        } else {
            // Show error message
            errorMessage.textContent = response.error || 'Wystapil nieznany blad';
            errorContainer.style.display = 'block';
        }
    } catch (e) {
        // If response is not JSON, show generic error
        errorMessage.textContent = 'Blad komunikacji z serwerem';
        errorContainer.style.display = 'block';
    }
}

// Obsługa odpowiedzi przycisków (start, kontynuacja, anulowanie) zamiast
// atrybutów hx-on: htmx wykonuje je przez Function(), czego CSP bez
// 'unsafe-eval' nie wpuści. Delegacja na document obejmuje też przycisk
// „Anuluj” z podmienianego panelu statusu (_task_status.html).
document.addEventListener('htmx:afterRequest', function(event) {
    var elt = event.detail && event.detail.elt;
    var rodzaj = elt && elt.getAttribute && elt.getAttribute('data-po-odpowiedzi');
    if (rodzaj === 'start') {
        handleStartResponse(event);
    } else if (rodzaj === 'odswiez-status') {
        refreshStatusPanel();
    }
});

// Also start polling on page load if there's an active task
document.addEventListener('DOMContentLoaded', function() {
    if (document.querySelector('.task-running')) {
        startStatusPolling();
    }
});
