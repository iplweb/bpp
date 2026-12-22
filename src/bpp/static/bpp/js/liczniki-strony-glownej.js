/*
 * Liczniki na stronie głównej uczelni (FD#635).
 *
 * 1. Linki liczników publikacji („Publikacje”, „Artykuły”, „Książki
 *    i rozdziały”…) mają data-liczniki-szukaj = id ukrytego formularza
 *    POST do BuildSearch (browse/liczniki_strony_glownej.html). Klik wysyła
 *    ten formularz, a token CSRF dokleja token-wyszukiwania.js — wynik to
 *    wyszukiwanie precyzyjne z ustawionym rodzajem wydawnictwa. Klik
 *    z Ctrl/Cmd/Shift albo środkowym przyciskiem zostawiamy przeglądarce
 *    (otworzy samą wyszukiwarkę w nowej karcie).
 *
 * 2. Animacja: gdy w konfiguratorze wyglądu włączono „Animuj liczniki”,
 *    CSS motywu ustawia na :root zmienną --liczniki-animacja: 1.
 *    Liczby (span[data-liczba]) odliczają wtedy od zera, gdy pojawią się
 *    na ekranie. Ukryte wersje liczników (display: none) nigdy nie wchodzą
 *    w widok, więc liczy tylko ta widoczna. Bez animacji przy
 *    prefers-reduced-motion.
 */
(function () {

    "use strict";

    var CZAS_MS = 1200;

    document.addEventListener("click", function (e) {
        if (e.defaultPrevented || e.button !== 0 ||
            e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) {
            return;
        }
        var link = e.target.closest && e.target.closest("a[data-liczniki-szukaj]");
        if (!link) {
            return;
        }
        var form = document.getElementById(link.getAttribute("data-liczniki-szukaj"));
        if (!(form instanceof HTMLFormElement)) {
            return;
        }
        e.preventDefault();
        if (typeof form.requestSubmit === "function") {
            form.requestSubmit();
        } else {
            form.dispatchEvent(new Event("submit", {bubbles: true, cancelable: true}));
        }
    });

    function animacjaWlaczona() {
        var wartosc = window.getComputedStyle(document.documentElement)
            .getPropertyValue("--liczniki-animacja");
        if ((wartosc || "").trim() !== "1") {
            return false;
        }
        return !(window.matchMedia &&
            window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    }

    // Ten sam zapis co formatuj_liczbe() w Pythonie: separator tysięcy
    // podejrzany z tekstu wyrenderowanego przez serwer („12 345”, „12,345”).
    function separator(tekst) {
        var m = /\d([^\d])\d{3}/.exec(tekst);
        return m ? m[1] : "\u00a0";
    }

    function formatuj(liczba, sep) {
        return String(liczba).replace(/\B(?=(\d{3})+(?!\d))/g, sep);
    }

    function odliczaj(el) {
        var cel = parseInt(el.getAttribute("data-liczba"), 10);
        var sep = separator(el.textContent);
        var start = null;

        function krok(teraz) {
            if (start === null) {
                start = teraz;
            }
            var postep = Math.min((teraz - start) / CZAS_MS, 1);
            // ease-out: szybko na początku, łagodnie do końca.
            var wartosc = Math.round(cel * (1 - Math.pow(1 - postep, 3)));
            el.textContent = formatuj(wartosc, sep);
            if (postep < 1) {
                window.requestAnimationFrame(krok);
            }
        }
        window.requestAnimationFrame(krok);
    }

    function uruchomAnimacje() {
        if (!("IntersectionObserver" in window) || !animacjaWlaczona()) {
            return;
        }
        var liczby = document.querySelectorAll("span[data-liczba]");
        var obserwator = new IntersectionObserver(function (wpisy) {
            wpisy.forEach(function (wpis) {
                if (wpis.isIntersecting) {
                    obserwator.unobserve(wpis.target);
                    odliczaj(wpis.target);
                }
            });
        }, {threshold: 0.4});
        Array.prototype.forEach.call(liczby, function (el) {
            if (isNaN(parseInt(el.getAttribute("data-liczba"), 10))) {
                return;
            }
            obserwator.observe(el);
        });
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", uruchomAnimacje);
    } else {
        uruchomAnimacje();
    }
})();
