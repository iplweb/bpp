/*
 * Odstęp treści admina od przyklejonego nagłówka.
 *
 * Nagłówek (menu + wyszukiwarka + okruszki) ma różną wysokość zależnie od
 * tego, ile wierszy zajęły ikony menu i czy wyszukiwarka zmieściła się obok
 * nich — tego nie da się wyrazić progami szerokości w CSS. Skrypt mierzy
 * nagłówek i ustawia --bpp-odstep-tresci (admin-menu.css) na jego wysokość
 * + 18 px, tak jak domyślnie robi Grappelli (62 + 18 = 80).
 */
(function () {
    "use strict";

    var ODSTEP = 18;

    function ustaw(naglowek) {
        var wysokosc = Math.ceil(naglowek.getBoundingClientRect().height);
        if (wysokosc > 0) {
            document.documentElement.style.setProperty(
                "--bpp-odstep-tresci", wysokosc + ODSTEP + "px"
            );
        }
    }

    function start() {
        var naglowek = document.getElementById("grp-header");
        // Okna podręczne (popup) nie mają menu — zostaje odstęp z CSS.
        if (!naglowek || !document.getElementById("nav-global-container")) {
            return;
        }
        ustaw(naglowek);
        if (window.ResizeObserver) {
            new ResizeObserver(function () {
                ustaw(naglowek);
            }).observe(naglowek);
        } else {
            window.addEventListener("resize", function () {
                ustaw(naglowek);
            });
        }
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", start);
    } else {
        start();
    }
})();
