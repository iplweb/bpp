/*
 * Generowanie oświadczeń — automatyczne pobranie gotowego pliku.
 *
 * Dawniej skrypt inline we fragmencie _progress.html; pod CSP bez
 * 'unsafe-inline' skrypt z fragmentu podmienianego przez htmx się nie wykona.
 * Kod siedzi więc na stronie (task_status.html) i reaguje na link
 * z atrybutem data-auto-download — przy pierwszym załadowaniu strony oraz po
 * każdej podmianie fragmentu (htmx:load). Pobranie startuje tylko raz.
 */
(function () {
    "use strict";

    function sprobujPobrac() {
        var downloadLink = document.querySelector("[data-auto-download]");
        if (downloadLink && !window.autoDownloadTriggered) {
            window.autoDownloadTriggered = true;
            // Small delay to ensure UI is visible first
            setTimeout(function () {
                window.location.href = downloadLink.href;
            }, 500);
        }
    }

    document.addEventListener("htmx:load", sprobujPobrac);
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", sprobujPobrac);
    } else {
        sprobujPobrac();
    }
})();
