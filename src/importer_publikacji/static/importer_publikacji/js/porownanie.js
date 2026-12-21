/**
 * Porównanie rekordu z CrossRef/PBN (FD#517/FD#518): „Zaznacz wszystkie różnice”\n * / „Odznacz wszystkie”.
 *
 * Dawniej skrypt inline w admin/wzbogacanie/porownanie.html (ostra CSP, docs/deweloper/csp.md).
 */
// „Zaznacz wszystkie różnice” / „Odznacz wszystkie”.
document.addEventListener("DOMContentLoaded", function () {
    // Opcje porządkujące przy zgodnych polach (FD#739) nie są
    // różnicami — „Zaznacz wszystkie różnice” ich nie zaznacza.
    var pola = document.querySelectorAll("input[name=pole]");
    document.querySelectorAll("[data-zaznacz]").forEach(function (przycisk) {
        przycisk.addEventListener("click", function () {
            var stan = przycisk.getAttribute("data-zaznacz") === "1";
            pola.forEach(function (pole) {
                if (stan && pole.hasAttribute("data-porzadkuje")) { return; }
                pole.checked = stan;
            });
        });
    });
});
