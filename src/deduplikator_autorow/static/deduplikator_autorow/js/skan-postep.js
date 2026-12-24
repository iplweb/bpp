/**
 * Deduplikator autorów: postęp skanowania w toku (odświeżanie co 3 s,
 * przeładowanie strony po zakończeniu). Adres statusu: data-url-status-skanu
 * elementu #deduplikator-konfiguracja. Dawniej skrypt inline.
 */
// Auto-refresh scan progress
(function() {
    var KONF = document.getElementById('deduplikator-konfiguracja').dataset;
    var T = JSON.parse(document.getElementById('deduplikator-teksty').textContent) || {};
    function t(klucz, wartosci) {
        var tekst = T[klucz] || klucz;
        Object.keys(wartosci || {}).forEach(function(nazwa) {
            tekst = tekst.split('%(' + nazwa + ')s').join(String(wartosci[nazwa]));
        });
        return tekst.split('%%').join('%');
    }
    function postep(data) {
        return t('postep', {
            procent: data.progress_percent,
            zeskanowano: data.authors_scanned,
            wszystkich: data.total_authors_to_scan
        });
    }
    // Ikona + tekst; tekst wstawiany jako tekst, nie HTML.
    function ustawEta(element, tekst) {
        var ikona = document.createElement('span');
        ikona.className = 'fi-clock';
        element.replaceChildren(ikona, ' ' + tekst);
    }
    var refreshInterval = setInterval(function() {
        fetch(KONF.urlStatusSkanu)
            .then(function(response) { return response.json(); })
            .then(function(data) {
                if (data.finished) {
                    clearInterval(refreshInterval);
                    location.reload();
                } else {
                    // Update sidebar progress
                    document.getElementById('scan-progress-bar').style.width = data.progress_percent + '%';
                    document.getElementById('scan-progress-text').textContent =
                        postep(data);
                    document.getElementById('scan-duplicates-text').textContent =
                        t('znaleziono_duplikatow', {liczba: data.duplicates_found});
                    // Update ETA
                    var etaElement = document.getElementById('scan-eta-text');
                    if (etaElement && data.eta_seconds !== null) {
                        var etaMinutes = Math.floor(data.eta_seconds / 60);
                        var etaSecondsRest = data.eta_seconds % 60;
                        var etaStr = '';
                        if (etaMinutes > 0) {
                            etaStr = etaMinutes + ' min ' + etaSecondsRest + ' s';
                        } else {
                            etaStr = etaSecondsRest + ' s';
                        }
                        ustawEta(etaElement, t('pozostalo', {czas: etaStr, godzina: data.eta_time}));
                    } else if (etaElement) {
                        ustawEta(etaElement, t('eta_obliczanie'));
                    }
                    // Update main content progress (if exists)
                    var mainBar = document.getElementById('main-scan-progress-bar');
                    var mainText = document.getElementById('main-scan-progress-text');
                    if (mainBar) {
                        mainBar.style.width = data.progress_percent + '%';
                    }
                    if (mainText) {
                        mainText.textContent = postep(data);
                    }
                    // Update main ETA
                    var mainEtaElement = document.getElementById('main-scan-eta-text');
                    if (mainEtaElement && data.eta_seconds !== null) {
                        var etaMinutes = Math.floor(data.eta_seconds / 60);
                        var etaSecondsRest = data.eta_seconds % 60;
                        var etaStr = '';
                        if (etaMinutes > 0) {
                            etaStr = etaMinutes + ' min ' + etaSecondsRest + ' s';
                        } else {
                            etaStr = etaSecondsRest + ' s';
                        }
                        ustawEta(mainEtaElement, t('pozostalo', {czas: etaStr, godzina: data.eta_time}));
                    } else if (mainEtaElement) {
                        ustawEta(mainEtaElement, t('eta_obliczanie'));
                    }
                }
            })
            .catch(function(err) {
                console.error('Error fetching scan status:', err);
            });
    }, 3000);  // Refresh every 3 seconds
})();
