// Karta „Metryki” na stronie rekordu: znaczki (Altmetric, Dimensions, PlumX,
// scite) ładują się asynchronicznie, a serwis bez danych zostawia pusty
// element. Karta startuje poza ekranem (ma wymiary, więc znaczki się
// rysują) i pojawia się dopiero, gdy któryś znaczek ma niezerową wysokość.
// Gdy żaden nic nie pokaże, karta zostaje niewidoczna — bez pustej ramki.
(function () {
    "use strict";

    function pokaz(karta) {
        karta.style.position = "";
        karta.style.left = "";
        karta.style.visibility = "";
    }

    function obserwuj(karta) {
        var znaczki = karta.querySelectorAll(".znaczek-metryk");
        if (!znaczki.length || typeof ResizeObserver === "undefined") {
            pokaz(karta);
            return;
        }
        var obserwator = new ResizeObserver(function () {
            for (var i = 0; i < znaczki.length; i++) {
                if (znaczki[i].offsetHeight > 0) {
                    pokaz(karta);
                    obserwator.disconnect();
                    return;
                }
            }
        });
        for (var i = 0; i < znaczki.length; i++) {
            obserwator.observe(znaczki[i]);
        }
    }

    function start() {
        var karty = document.querySelectorAll(".karta-metryk");
        for (var i = 0; i < karty.length; i++) {
            obserwuj(karty[i]);
        }
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", start);
    } else {
        start();
    }
})();
