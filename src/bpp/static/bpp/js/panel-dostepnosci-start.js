/*
 * Panel ułatwień dostępu — ustawienia z localStorage jako atrybuty <html>,
 * zanim strona się narysuje (panel_dostepnosci.html, panel-dostepnosci.js).
 *
 * Ładowany synchronicznie na KOŃCU <head> (bare.html, za arkuszami stylów):
 * skrypt i tak wykonuje się przed pierwszym rysowaniem, a arkusz wysokiego
 * kontrastu, który tu dołączamy, ląduje za arkuszem motywu i arkuszami
 * dostawców — wygrywa z nimi kolejnością. Gotowy element <link> leży
 * w <template id="bpp-wysoki-kontrast-szablon"> (bare.html) i jest tylko
 * klonowany — bez składania adresu w skrypcie.
 *
 * Wpis „bpp-dostepnosc” (JSON): kontrast "wysoki"/"normalny", ruch
 * "mniej"/"normalny", tekst "1"/"2"/"3", odstepy/czcionka/do-lewej/linki/
 * fokus: true. Bez wpisu kontrast i ruch idą za ustawieniami systemu
 * (prefers-contrast: more, prefers-reduced-motion: reduce). Nic nie trafia
 * na serwer, więc strony w cache są takie same dla wszystkich.
 */
(function () {
    var html = document.documentElement;
    var skrypt = document.currentScript;
    // Podgląd konfiguratora wyglądu: ramki pokazują sam motyw.
    if (skrypt && skrypt.hasAttribute("data-podglad")) return;

    function system(zapytanie) {
        return !!(window.matchMedia && window.matchMedia(zapytanie).matches);
    }

    var u = {};
    try {
        u = JSON.parse(window.localStorage.getItem("bpp-dostepnosc") || "{}") || {};
    } catch (e) {
        // localStorage zablokowany (SecurityError) albo wpis nie jest JSON-em
        // (SyntaxError) — strona z ustawieniami domyślnymi.
        if (e.name !== "SecurityError" && !(e instanceof SyntaxError)) throw e;
    }
    if (typeof u !== "object") u = {};

    if (u.tekst === "1" || u.tekst === "2" || u.tekst === "3") {
        html.setAttribute("data-tekst", u.tekst);
    }
    if (u.ruch ? u.ruch === "mniej" : system("(prefers-reduced-motion: reduce)")) {
        html.setAttribute("data-dostepnosc-ruch", "");
    }
    ["odstepy", "czcionka", "do-lewej", "linki", "fokus"].forEach(function (k) {
        if (u[k] === true) html.setAttribute("data-dostepnosc-" + k, "");
    });

    if (u.kontrast ? u.kontrast === "wysoki" : system("(prefers-contrast: more)")) {
        html.setAttribute("data-kontrast", "wysoki");
        // Szablon ma blocking="render": arkusz dołączony skryptem inaczej nie
        // wstrzymuje rysowania (Chrome, Safari) i mignęłaby zwykła strona.
        var szablon = document.getElementById("bpp-wysoki-kontrast-szablon");
        if (szablon && szablon.content) {
            document.head.appendChild(szablon.content.cloneNode(true));
        }
    }
})();
