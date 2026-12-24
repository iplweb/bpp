/*
 * Lista kolejki eksportu do PBN — auto-odświeżanie tabeli i liczników.
 * Przeniesione ze skryptu inline (CSP bez 'unsafe-inline'). Adres liczników
 * w data-counts-url elementu #export-queue-table.
 */
document.addEventListener('DOMContentLoaded', function() {
    var refreshToggle = document.getElementById('auto-refresh-toggle');
    var tableDiv = document.getElementById('export-queue-table');
    var progressContainer = document.getElementById('progress-container');
    var progressBar = document.getElementById('progress-bar');
    var refreshInterval = null;

    // Load saved preference from localStorage
    var savedPreference = localStorage.getItem('pbn_export_queue_auto_refresh');
    if (savedPreference === 'true') {
        refreshToggle.checked = true;
        startAutoRefresh();
    }

    refreshToggle.addEventListener('change', function() {
        localStorage.setItem('pbn_export_queue_auto_refresh', refreshToggle.checked);
        if (refreshToggle.checked) {
            startAutoRefresh();
        } else {
            stopAutoRefresh();
        }
    });

    function startAutoRefresh() {
        // Show progress bar
        progressContainer.classList.add('active');

        // Reset animation
        progressBar.style.animation = 'none';
        void progressBar.offsetHeight; // Trigger reflow
        progressBar.style.animation = 'countdown 5s linear infinite';

        // Initial refresh
        refreshTable();
        refreshCounts();

        // Set up interval for continuous polling
        refreshInterval = setInterval(function() {
            refreshTable();
            refreshCounts();
            // Reset animation
            progressBar.style.animation = 'none';
            void progressBar.offsetHeight; // Trigger reflow
            progressBar.style.animation = 'countdown 5s linear infinite';
        }, 5000);
    }

    function stopAutoRefresh() {
        // Hide progress bar
        progressContainer.classList.remove('active');

        // Clear the interval
        if (refreshInterval) {
            clearInterval(refreshInterval);
            refreshInterval = null;
        }

        // Stop animation
        progressBar.style.animation = 'none';
    }

    function refreshTable() {
        // Get current URL with all parameters
        var url = tableDiv.getAttribute('hx-get');
        htmx.ajax('GET', url, {target: '#export-queue-table', swap: 'innerHTML'});
    }

    function refreshCounts() {
        // Fetch updated counts from the server
        fetch(tableDiv.dataset.countsUrl)
            .then(response => response.json())
            .then(data => {
                // Update all count displays
                updateButtonCount('all', data.total_count);
                updateButtonCount('true', data.success_count);
                updateButtonCount('false', data.error_count);
                updateButtonCount('none', data.pending_count);
                updateButtonCount('MERYT', data.error_merytoryczny_count);
                updateTechCounts(data.error_techniczny_count, data.error_techniczny_wpisy_count);

                // Update resend buttons counts
                updateResendButtonCount('error_tech', data.error_techniczny_count);
                updateResendButtonCount('waiting', data.waiting_count);
            })
            .catch(error => {
                console.error('Error fetching counts:', error);
            });
    }

    function updateButtonCount(filter, count) {
        var selector;
        if (filter === 'all') {
            selector = '.button-group a[href="?"]';
        } else if (filter === 'MERYT' || filter === 'TECH') {
            selector = '.button-group a[href^="?rodzaj_bledu=' + filter + '"]';
        } else {
            selector = '.button-group a[href^="?zakonczono_pomyslnie=' + filter + '"]';
        }
        var button = document.querySelector(selector);
        if (button) {
            // Find the count in parentheses and update it
            button.textContent = button.textContent.replace(/\(\d+\)/, '(' + count + ')');
        }
    }

    function updateTechCounts(rekordy, wpisy) {
        // Przycisk TECH ma dwa liczniki w osobnych spanach
        // (rekordy i wpisy), wiec nie podmieniamy calego tekstu.
        var rekordySpan = document.querySelector('.js-tech-rekordy');
        var wpisySpan = document.querySelector('.js-tech-wpisy');
        if (rekordySpan) {
            rekordySpan.textContent = rekordy;
        }
        if (wpisySpan) {
            wpisySpan.textContent = wpisy;
        }
    }

    // Liczba w nawiasie na przyciskach „Wyślij ponownie…” (data-ponow).
    // Podmieniamy tylko węzeł tekstowy — ikona w przycisku zostaje — oraz
    // liczbę w treści potwierdzenia (data-confirm). Przy zerze chowamy
    // cały formularz przycisku. Przycisk, którego nie było przy wczytaniu
    // strony (liczba 0), pojawi się dopiero po jej odświeżeniu.
    function podmienLiczbe(tekst, count) {
        return tekst.replace(/\(\d+\)/, '(' + count + ')');
    }

    function updateResendButtonCount(type, count) {
        var rodzaj = type === 'error_tech' ? 'techniczne' : 'autoryzacja';
        var button = document.querySelector('button[data-ponow="' + rodzaj + '"]');
        if (!button || count === undefined || count === null) {
            return;
        }
        button.childNodes.forEach(function(wezel) {
            if (wezel.nodeType === Node.TEXT_NODE && /\(\d+\)/.test(wezel.nodeValue)) {
                wezel.nodeValue = podmienLiczbe(wezel.nodeValue, count);
            }
        });
        if (button.dataset.confirm) {
            button.dataset.confirm = podmienLiczbe(button.dataset.confirm, count);
        }
        button.closest('form').hidden = count <= 0;
    }
});
