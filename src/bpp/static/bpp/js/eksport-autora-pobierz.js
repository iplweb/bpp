/*
 * Eksport prac autora (browse/eksport_autora/_progress.html): po
 * zakończeniu zadania pobierz plik automatycznie (raz na stronę).
 */
// Auto-download when task completes
(function() {
    var downloadLink = document.getElementById('download-link');
    if (downloadLink && !window.autoDownloadTriggered) {
        window.autoDownloadTriggered = true;
        // Small delay to ensure UI is visible first
        setTimeout(function() {
            window.location.href = downloadLink.href;
        }, 500);
    }
})();
