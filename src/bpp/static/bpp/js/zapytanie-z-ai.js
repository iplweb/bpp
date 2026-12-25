/**
 * „Szukaj zapytaniem”: przycisk kopiujący zapytanie ułożone przez AI.
 *
 * Teksty są w szablonie (data-*).
 */
(function () {
    "use strict";

    var ramka = document.querySelector("[data-zapytanie-z-ai]");
    if (!ramka) {
        return;
    }
    var pole = ramka.querySelector("[data-zapytanie-do-skopiowania]");
    var status = ramka.querySelector("[data-status]");

    function skopiuj() {
        // Bez HTTPS przeglądarka nie udostępnia navigator.clipboard.
        if (navigator.clipboard && window.isSecureContext) {
            return navigator.clipboard.writeText(pole.value);
        }
        pole.select();
        return document.execCommand("copy")
            ? Promise.resolve()
            : Promise.reject(new Error("Przeglądarka odrzuciła kopiowanie"));
    }

    ramka.querySelector("[data-kopiuj-zapytanie]").addEventListener("click", function () {
        skopiuj().then(function () {
            status.textContent = status.getAttribute("data-skopiowano");
        }).catch(function (blad) {
            console.error("Nie udało się skopiować zapytania", blad);
            pole.select(); // zaznaczone, wystarczy Ctrl+C
            status.textContent = status.getAttribute("data-blad");
        });
    });
})();
