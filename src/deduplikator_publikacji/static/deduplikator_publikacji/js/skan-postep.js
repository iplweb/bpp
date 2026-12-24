/**
 * Deduplikator publikacji: postęp trwającego skanowania (co 3 s), po
 * zakończeniu przeładowanie strony. Adres statusu z data-url-statusu
 * elementu #skan-postep. Dawniej skrypt inline (CSP bez 'unsafe-inline').
 */
(function () {
    var konf = document.getElementById('skan-postep');
    if (!konf) {
        return;
    }
    var adres = konf.dataset.urlStatusu;

    function ustawTekst(id, tekst) {
        var el = document.getElementById(id);
        if (el) {
            el.textContent = tekst;
        }
    }

    var refreshInterval = setInterval(function () {
        fetch(adres)
            .then(function (response) { return response.json(); })
            .then(function (data) {
                if (data.finished) {
                    clearInterval(refreshInterval);
                    location.reload();
                    return;
                }
                var pasek = document.getElementById('scan-progress-bar');
                if (pasek) {
                    pasek.style.width = data.progress_percent + '%';
                }
                ustawTekst('scan-progress-text',
                    data.progress_percent + '% (' + data.publications_scanned + '/' +
                    data.total_publications_to_scan + ' publikacji)');
                ustawTekst('scan-duplicates-text',
                    'Znaleziono duplikatów: ' + data.duplicates_found);
                if (data.eta_seconds !== null && data.eta_seconds !== undefined) {
                    var etaMinutes = Math.floor(data.eta_seconds / 60);
                    var etaSecondsRest = data.eta_seconds % 60;
                    var etaStr = etaMinutes > 0
                        ? etaMinutes + ' min ' + etaSecondsRest + ' s'
                        : etaSecondsRest + ' s';
                    ustawTekst('scan-eta-content',
                        'Pozostało: ~' + etaStr + ' (zakończenie ok. ' + data.eta_time + ')');
                } else {
                    ustawTekst('scan-eta-content', 'ETA: obliczanie...');
                }
            })
            .catch(function (err) {
                console.error('Error fetching scan status:', err);
            });
    }, 3000);
})();
