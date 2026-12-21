/*
 * Menu górne zwinięte do ikony „Menu” — przewidywanie przed CSS
 * (bare.html, <head>, zaraz po panel-dostepnosci-start.js).
 *
 * Czy pasek mieści się w jednym wierszu, mierzy dopiero
 * top-bar-zwijanie.js, po inicjalizacji Foundation. Żeby na kolejnych
 * stronach szeroki, zawinięty pasek nie mignął przed zwinięciem, ten skrypt
 * ustawia klasę `bpp-menu-zwiniete` od razu — według poprzednich pomiarów
 * zapisanych w localStorage dla tego samego języka i ustawień dostępności.
 * Pomyłkę poprawia pomiar po inicjalizacji.
 *
 * Osobny plik zamiast skryptu inline — ostra polityka CSP
 * (docs/administrator/zaawansowane.md).
 */
(function () {
    "use strict";
    var html = document.documentElement;

    function klucz() {
        var cechy = [html.lang || ""];
        for (var i = 0; i < html.attributes.length; i++) {
            var nazwa = html.attributes[i].name;
            if (nazwa.indexOf("data-dostepnosc-") === 0) {
                cechy.push(nazwa);
            }
        }
        return cechy.sort().join("|");
    }

    var pomiary = null;
    try {
        pomiary = JSON.parse(
            window.localStorage.getItem("bpp-menu-zwiniete") || "null",
        );
    } catch (e) {
        // localStorage zablokowany (SecurityError) albo wpis nie jest
        // JSON-em — bez przewidywania, zmierzy top-bar-zwijanie.js.
        pomiary = null;
    }

    var wpis = pomiary && pomiary[klucz()];
    var szerokosc = window.innerWidth;
    if (
        wpis &&
        typeof wpis.zawija === "number" &&
        szerokosc >= 640 &&
        szerokosc <= wpis.zawija
    ) {
        html.classList.add("bpp-menu-zwiniete");
    }

    // Wspólne z top-bar-zwijanie.js.
    window.bppMenuZwijanieKlucz = klucz;
})();
