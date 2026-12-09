/*
 * Strona jednostki (browse/jednostka.html): pasek nawigacji po sekcjach
 * (pokazywany, gdy listy jednostek nie mieszczą się w oknie).
 */
$(document).ready(function(){
    showOrHideNav();
    initSekcjeNav();
});
$(window).resize(showOrHideNav);

/* Nawigacja po sekcjach: klik w pozycję paska ma zostawić
   nagłówek sekcji POD paskiem, a nie pod nim schować. Całą
   arytmetykę belek (top bar, breadcrumbs, sam pasek) robi
   window.bpp.scrollToVisible -- tutaj tylko przechwytujemy
   klik i podświetlamy aktywną pozycję. */
function initSekcjeNav() {
    var nav = document.getElementById("navStickyContainer");
    if (!nav || !window.bpp || !window.bpp.scrollToVisible)
        return;

    var links = Array.prototype.slice.call(
        nav.querySelectorAll('a[href^="#"]'));
    var sections = links.map(function (link) {
        return document.getElementById(
            link.getAttribute("href").slice(1));
    });

    links.forEach(function (link, i) {
        link.addEventListener("click", function (e) {
            if (!sections[i]) return;
            e.preventDefault();
            window.bpp.scrollToVisible(sections[i]);
            if (window.history && window.history.replaceState) {
                window.history.replaceState(
                    null, "", link.getAttribute("href"));
            }
        });
    });

    /* Aktywna jest ostatnia sekcja, której nagłówek przeszedł
       już pod dolną krawędź paska -- mierzoną z paska, więc
       bez zaszytych pikseli. */
    var pending = false;
    /* scrollToVisible zostawia kilka pikseli oddechu pod
       paskiem, więc nagłówek docelowej sekcji ląduje minimalnie
       PONIŻEJ jego krawędzi -- bez tego zapasu podświetlenie
       zostawałoby na sekcji poprzedniej. */
    var LUZ_PODSWIETLENIA = 16;
    function markActive() {
        pending = false;
        var line = nav.getBoundingClientRect().bottom
            + LUZ_PODSWIETLENIA;
        var current = -1;
        sections.forEach(function (section, i) {
            if (section
                && section.getBoundingClientRect().top <= line)
                current = i;
        });
        links.forEach(function (link, i) {
            link.classList.toggle("is-active", i === current);
        });
    }
    window.addEventListener("scroll", function () {
        if (pending) return;
        pending = true;
        window.requestAnimationFrame(markActive);
    }, {passive: true});
    markActive();

    /* Wejście z #kotwicą w adresie: przeglądarka skacze na
       surowy anchor, więc po załadowaniu ustawiamy go jeszcze
       raz -- tym razem pod paskiem. */
    if (window.location.hash) {
        var target = document.getElementById(
            window.location.hash.slice(1));
        if (target && sections.indexOf(target) !== -1) {
            window.bpp.scrollToVisible(
                target, {behavior: "instant"});
        }
    }
}

function showOrHideNav() {
    /* decyzja o ukryciu lub pokazaniu nawigacji opiera się na określeniu, czy wyszła poza
    okno. W tym celu pobieramy zmienną y (top) DIVa z listą jednostek i sprawdzamy, czy
    po dodaniu go do wysokosci tej listy wyjdzie poza okno. Jeżeli tak -> wyświetlamy nawigację.

    Funkcja uruchamiana po zmianie rozmiaru okna.
     */
    var listyJednostek = $("#listyJednostek").height();
    var win = $(window).height();
    var navContainer = $("#navStickyContainer");

    if (listyJednostek && navContainer.length > 0) {
        var top = document.getElementById("listyJednostek").getBoundingClientRect().top;

        if (listyJednostek < win - top)
            navContainer.hide();
        else
            navContainer.show();
    }
}
