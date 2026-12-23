/*
 * Pasek górny i okruszki (base.html, początek <body>):
 *
 * - klawisz „/” poza polem formularza otwiera globalne wyszukiwanie,
 * - adjustBreadcrumbsPosition() — położenie okruszków pod paskiem menu
 *   i zmienne CSS dla dodatkowych pasków sticky (wołana też z
 *   pasek-porad.js po zamknięciu porady),
 * - telefon: pasek menu chowa się przy przewijaniu w dół i wraca przy
 *   pierwszym ruchu w górę (klasa bpp-pasek-schowany na <html>).
 */
document.addEventListener("DOMContentLoaded", function () {
    document.addEventListener("keydown", function (e) {
        // „/” poza polem tekstowym — zamiast szukania w stronie przeglądarki.
        if (e.key === "/" && !$(e.target).is("input, textarea, select")) {
            e.preventDefault();
            if (typeof openGlobalSearch === "function") {
                openGlobalSearch(null, true); // true = otwarte z klawiatury
            }
        }
    });
});

function adjustBreadcrumbsPosition() {
    var topBar = document.querySelector("nav.sticky-header")
        || document.getElementById("example-menu");
    var breadcrumbs = document.getElementById("breadcrumbs-wrapper");

    var topBarHeight = topBar ? topBar.getBoundingClientRect().height : 0;
    // Układ telefonu: rozwinięte menu powiększa <nav>, a „resize” przychodzi
    // też wtedy (chowanie paska adresu) — stałą belką jest sam pasek tytułowy.
    var titleBar = document.querySelector("nav.sticky-header .title-bar");
    if (titleBar && titleBar.offsetHeight) {
        topBarHeight = titleBar.offsetHeight;
    }
    // Okruszki liczą się tylko przyklejone (na telefonie odjeżdżają z treścią).
    var breadcrumbsHeight = breadcrumbs
        && window.getComputedStyle(breadcrumbs).position === "sticky"
        ? breadcrumbs.getBoundingClientRect().height : 0;

    if (breadcrumbs) {
        breadcrumbs.style.top = topBarHeight + "px";
    }

    /* Kontrakt dla wszystkich *dodatkowych* pasków sticky na stronie
       (np. nawigacja po sekcjach jednostki): --bpp-sticky-offset to
       dolna krawędź stałych belek (top bar + breadcrumbs). Paski
       ustawiają się pod nią zamiast zgadywać sztywne piksele. */
    document.documentElement.style.setProperty(
        "--bpp-topbar-height", topBarHeight + "px");
    document.documentElement.style.setProperty(
        "--bpp-sticky-offset", (topBarHeight + breadcrumbsHeight) + "px");
}

document.addEventListener("DOMContentLoaded", adjustBreadcrumbsPosition);
window.addEventListener("resize", adjustBreadcrumbsPosition);
// Po inicjalizacji Foundation (może zmienić wysokości).
$(document).ready(function () {
    setTimeout(adjustBreadcrumbsPosition, 10);
});

/* Telefon: chowanie paska menu przy przewijaniu w dół. */
document.addEventListener("DOMContentLoaded", function () {
    // Ten sam warunek co mixin bpp-ekran-telefonu (_tryb-telefonu.scss).
    var EKRAN_TELEFONU = "screen and (max-width: 639px), "
        + "screen and (max-height: 500px) and (pointer: coarse)";
    // Tyle pikseli w jedną stronę trzeba przewinąć, żeby pasek zareagował
    // (drżenie palca nie może nim migać).
    var PROG = 8;

    var pasek = document.querySelector("nav.sticky-header");
    if (!pasek) {
        return;
    }
    var ekran = window.matchMedia(EKRAN_TELEFONU);
    var html = document.documentElement;

    // Bez „odbicia” iOS poza początek i koniec strony.
    function pozycja() {
        var maks = Math.max(0, html.scrollHeight - window.innerHeight);
        return Math.min(Math.max(0, window.scrollY), maks);
    }

    var ostatnia = pozycja();
    var zwrot = ostatnia; // gdzie ostatnio zmienił się kierunek
    var wDol = false;

    function pokaz() {
        html.classList.remove("bpp-pasek-schowany");
    }

    // Rozwinięte menu, podmenu, panel ułatwień albo fokus klawiatury.
    // :focus-visible, nie :focus — po stuknięciu palcem fokus zostaje na
    // przycisku i pasek nie schowałby się już nigdy.
    function wUzyciu() {
        return !!pasek.querySelector(
            '[aria-expanded="true"], .is-active, details[open], :focus-visible');
    }

    window.addEventListener("scroll", function () {
        var y = pozycja();
        if (y !== ostatnia && (y > ostatnia) !== wDol) {
            wDol = y > ostatnia;
            zwrot = ostatnia;
        }
        ostatnia = y;

        if (!ekran.matches || y <= pasek.offsetHeight) {
            pokaz();
        } else if (Math.abs(y - zwrot) >= PROG) {
            if (wDol && !wUzyciu()) {
                html.classList.add("bpp-pasek-schowany");
            } else if (!wDol) {
                pokaz();
            }
        }
    }, { passive: true });

    pasek.addEventListener("focusin", pokaz);
    // Obrót telefonu albo zmiana okna.
    ekran.addEventListener("change", pokaz);
});
