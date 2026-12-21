/**
 * Odświeżenie całej strony po czasie podanym w atrybucie
 * data-odswiez-strone-po (ms). Zastępuje skrypty inline
 * `setTimeout(… location.reload() …)` z _brak_metryk.html i z fragmentu
 * htmx partials/status_box.html — skrypt we fragmencie htmx nie wykona się
 * pod CSP bez 'unsafe-inline', więc znacznik przychodzi we fragmencie,
 * a kod jest tutaj: przy załadowaniu strony i po każdym htmx:load.
 * Każdy znacznik planuje odświeżenie najwyżej raz.
 */
(function () {
    "use strict";

    function zaplanuj() {
        var znaczniki = document.querySelectorAll(
            "[data-odswiez-strone-po]:not([data-odswiez-zaplanowane])"
        );
        Array.prototype.forEach.call(znaczniki, function (el) {
            el.setAttribute("data-odswiez-zaplanowane", "");
            var ms = parseInt(el.getAttribute("data-odswiez-strone-po"), 10);
            setTimeout(function () {
                window.location.reload();
            }, isNaN(ms) ? 0 : ms);
        });
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", zaplanuj);
    } else {
        zaplanuj();
    }
    document.addEventListener("htmx:load", zaplanuj);
})();
