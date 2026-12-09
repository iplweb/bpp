/*
 * Strona edycji w module redagowania otwarta z szybkiego wyszukiwania
 * z kotwicą #ustawienie-<pole> (np. ustawienia Uczelni): rozwija zwiniętą
 * sekcję (Grappelli), przewija do pola (z poprawką na przyklejone paski —
 * window.bpp.scrollToVisible) i na kilka sekund je podświetla.
 */
(function () {
    "use strict";

    var KOTWICA = /^#ustawienie-([a-z0-9_]+)$/;

    function rozwinSekcje(el) {
        for (var p = el; p; p = p.parentElement) {
            if (p.classList && p.classList.contains("grp-closed")) {
                p.classList.remove("grp-closed");
                p.classList.add("grp-open");
            }
        }
    }

    function znajdzWiersz(pole) {
        // Grappelli dodaje nazwę pola jako klasę wiersza formularza.
        var wiersz = document.querySelector(
            "#grp-content-container .grp-row." + pole +
            ", #grp-content-container .form-row." + pole
        );
        if (wiersz) {
            return wiersz;
        }
        var input = document.getElementById("id_" + pole);
        return input ? (input.closest(".grp-row, .form-row") || input) : null;
    }

    function pokaz() {
        var m = KOTWICA.exec(window.location.hash);
        if (!m) {
            return;
        }
        var wiersz = znajdzWiersz(m[1]);
        if (!wiersz) {
            return;
        }
        // Pole w nieaktywnej zakładce formularza (grp_tabs) — pokaż ją.
        if (window.grappelli && window.grappelli.showTabFor) {
            window.grappelli.showTabFor(wiersz);
        }
        rozwinSekcje(wiersz);
        if (window.bpp && window.bpp.scrollToVisible) {
            window.bpp.scrollToVisible(wiersz);
        } else {
            wiersz.scrollIntoView({block: "center"});
        }
        wiersz.classList.add("bpp-ustawienie-podswietlone");
        wiersz.style.transition = "box-shadow .3s, background-color .3s";
        wiersz.style.boxShadow = "0 0 0 3px #e0a800";
        wiersz.style.backgroundColor = "rgba(224, 168, 0, .15)";
        window.setTimeout(function () {
            wiersz.style.boxShadow = "";
            wiersz.style.backgroundColor = "";
            wiersz.classList.remove("bpp-ustawienie-podswietlone");
        }, 4000);
    }

    // Po pełnym załadowaniu: wcześniej skrypty Grappelli i auto-otwieranie
    // sekcji z change_form.html jeszcze przestawiają układ strony.
    window.addEventListener("load", pokaz);
    window.addEventListener("hashchange", pokaz);
})();
