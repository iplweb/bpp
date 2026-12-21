/**
 * Strona wydruku (np. oświadczenia): po wczytaniu od razu otwiera okno
 * drukowania, a gdy okno przeglądarki wróci do pierwszego planu (wydruk
 * zakończony albo anulowany) — zamyka kartę.
 *
 * Zastępuje dawne <body onload="window.print()" onfocus="window.close()">,
 * które blokowałaby polityka CSP bez 'unsafe-inline'.
 */
(function () {
    "use strict";
    window.addEventListener("load", function () {
        window.print();
    });
    window.addEventListener("focus", function () {
        window.close();
    });
})();
