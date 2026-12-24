/**
 * Zakładki formularza (grappelli ``grp_tabs``) na telefonie: jeden rząd
 * przewijany palcem w bok (CSS: _admin-waskie-ekrany.scss).
 *
 * Skrypt:
 * - przesuwa rząd tak, żeby wybrana zakładka była widoczna (przy otwarciu
 *   strony i po każdej zmianie zakładki — także przez skrypt, np. „pokaż
 *   pole” albo pierwszy błąd),
 * - zaznacza klasami ``bpp-zakladki-dalej-lewo`` / ``-prawo``, że z danej
 *   strony są jeszcze zakładki (CSS wygasza wtedy krawędź rzędu).
 *
 * Gdy rząd się mieści (szerszy ekran — zakładki się zawijają), nic nie robi.
 */
(function () {
    "use strict";

    function krawedzie(nav) {
        var max = nav.scrollWidth - nav.clientWidth;
        nav.classList.toggle("bpp-zakladki-dalej-lewo", nav.scrollLeft > 1);
        nav.classList.toggle("bpp-zakladki-dalej-prawo", nav.scrollLeft < max - 1);
    }

    function pokazWybrana(nav, plynnie) {
        if (nav.scrollWidth <= nav.clientWidth) {
            krawedzie(nav);
            return;
        }
        var wybrana = nav.querySelector(".grp-tab.grp-selected");
        if (wybrana) {
            var li = wybrana.parentElement;
            // Wybrana zakładka na środku rzędu (scrollLeft sam się przycina
            // do zakresu). Tylko w poziomie — strona nie skacze w pionie.
            var cel = li.offsetLeft - (nav.clientWidth - li.offsetWidth) / 2;
            var bezAnimacji = !plynnie || window.matchMedia(
                "(prefers-reduced-motion: reduce)"
            ).matches;
            nav.scrollTo({ left: cel, behavior: bezAnimacji ? "auto" : "smooth" });
        }
        krawedzie(nav);
    }

    function przygotuj(nav) {
        if (nav.dataset.bppPrzewijane) {
            return;
        }
        nav.dataset.bppPrzewijane = "1";
        nav.addEventListener("scroll", function () {
            krawedzie(nav);
        }, { passive: true });
        pokazWybrana(nav, false);
    }

    function wszystkie() {
        return document.querySelectorAll(".grp-tabs.grp-tabs-enabled > .grp-tabs-nav");
    }

    function start() {
        wszystkie().forEach(przygotuj);
        // grappelli zgłasza zmianę zakładki zdarzeniem jQuery „grp-tab-shown”
        // na kontenerze zakładek — natywny addEventListener go nie widzi.
        if (window.grp && window.grp.jQuery) {
            window.grp.jQuery(document).on("grp-tab-shown", ".grp-tabs", function () {
                var nav = this.querySelector(":scope > .grp-tabs-nav");
                if (nav) {
                    przygotuj(nav);
                    pokazWybrana(nav, true);
                }
            });
        }
        // Na telefonie „resize” przychodzi też przy chowaniu paska adresu —
        // nie przesuwamy wtedy rzędu, który użytkownik sam przewinął.
        window.addEventListener("resize", function () {
            wszystkie().forEach(krawedzie);
        });
    }

    // Po skryptach grappelli (włączają zakładki na DOMContentLoaded).
    if (document.readyState === "complete") {
        start();
    } else {
        window.addEventListener("load", start);
    }
})();
