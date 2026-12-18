/*
 * Pasek górny i okruszki (base.html, początek <body>):
 *
 * - klawisz „/” poza polem formularza otwiera globalne wyszukiwanie,
 * - adjustBreadcrumbsPosition() — położenie okruszków pod paskiem menu
 *   i zmienne CSS dla dodatkowych pasków sticky (wołana też z
 *   pasek-porad.js po zamknięciu porady).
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
    var breadcrumbsHeight = breadcrumbs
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
