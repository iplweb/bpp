/*
 * Komparator udziałów BPP-PBN — status zadania przebudowy rozbieżności.
 * Przeniesione ze skryptu inline (CSP bez 'unsafe-inline'). Adresy i teksty
 * w data-* elementu #status-container.
 */
let intervalId = null;
const dane = document.getElementById('status-container').dataset;
const taskId = dane.taskId;

// Komunikat zadania (także treść wyjątku) wstawiamy jako tekst.
function pokazStatus(klasa, ikona, tekst) {
    const ramka = document.createElement('div');
    ramka.className = 'alert-box ' + klasa;
    const znak = document.createElement('span');
    znak.className = ikona;
    ramka.append(znak, ' ' + tekst);
    document.getElementById('status-container').replaceChildren(ramka);
}

function updateUI(data) {
    const progressContainer = document.getElementById('progress-container');
    const statsContainer = document.getElementById('stats-container');
    const progressBar = document.getElementById('progress-bar');
    const progressText = document.getElementById('progress-text');

    if (data.status === 'PENDING') {
        pokazStatus('info', 'fi-clock', dane.tOczekuje);
        progressContainer.style.display = 'none';
        statsContainer.style.display = 'none';
    } else if (data.status === 'PROGRESS') {
        pokazStatus('info', 'fi-loop', data.message || dane.tPrzetwarzanie);

        if (data.total > 0) {
            progressContainer.style.display = 'block';
            const percentage = Math.round((data.current / data.total) * 100);
            progressBar.style.width = percentage + '%';
            progressText.textContent = percentage + '%';
        }

        if (data.stats) {
            statsContainer.style.display = 'block';
            document.getElementById('stat-processed').textContent = data.stats.processed || 0;
            document.getElementById('stat-discrepancies').textContent = data.stats.discrepancies_found || 0;
            document.getElementById('stat-missing-publication').textContent = data.stats.missing_publication || 0;
            document.getElementById('stat-missing-autor').textContent = data.stats.missing_autor || 0;
            document.getElementById('stat-missing-link').textContent = data.stats.missing_link || 0;
            document.getElementById('stat-errors').textContent = data.stats.errors || 0;
        }
    } else if (data.status === 'SUCCESS') {
        pokazStatus('success', 'fi-check', data.message || dane.tZakonczone);
        progressContainer.style.display = 'block';
        progressBar.style.width = '100%';
        progressText.textContent = '100%';

        if (data.stats) {
            statsContainer.style.display = 'block';
            document.getElementById('stat-processed').textContent = data.stats.processed || 0;
            document.getElementById('stat-discrepancies').textContent = data.stats.discrepancies_found || 0;
            document.getElementById('stat-missing-publication').textContent = data.stats.missing_publication || 0;
            document.getElementById('stat-missing-autor').textContent = data.stats.missing_autor || 0;
            document.getElementById('stat-missing-link').textContent = data.stats.missing_link || 0;
            document.getElementById('stat-errors').textContent = data.stats.errors || 0;
        }

        // Stop auto-refresh on success
        if (intervalId) {
            clearInterval(intervalId);
            intervalId = null;
        }

        // Przekieruj na stronę główną po 3 sekundach
        setTimeout(function() {
            window.location.href = dane.listUrl;
        }, 3000);
    } else if (data.status === 'FAILURE' || data.status === 'ERROR') {
        pokazStatus('alert', 'fi-x', dane.tBlad + ' ' + (data.message || dane.tNieznanyBlad));
        progressContainer.style.display = 'none';

        // Stop auto-refresh on error
        if (intervalId) {
            clearInterval(intervalId);
            intervalId = null;
        }
    }
}

function checkStatus() {
    fetch(dane.apiUrl)
        .then(response => response.json())
        .then(data => {
            updateUI(data);
        })
        .catch(error => {
            console.error('Error fetching status:', error);
            pokazStatus('alert', 'fi-x', dane.tBladPobierania + ' ' + error);
        });
}

// Initial check
checkStatus();

// Auto-refresh every 2 seconds
intervalId = setInterval(checkStatus, 2000);

// Clean up on page unload
window.addEventListener('beforeunload', function() {
    if (intervalId) {
        clearInterval(intervalId);
    }
});
