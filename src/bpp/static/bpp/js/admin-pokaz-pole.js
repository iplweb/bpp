/*
 * Formularz w module redagowania: window.bpp.pokazPole(pole) pokazuje
 * użytkownikowi pole formularza — przełącza na zakładkę, w której leży
 * (grp_tabs, grappelli.showTabFor), rozwija zwiniętą sekcję, przewija do
 * pola (window.bpp.scrollToVisible) i ustawia w nim kursor.
 *
 * Dla przycisków, które sprawdzają pole z INNEJ zakładki (np. „Uzupełnij
 * punktację” w zakładce „Punktacja i ewaluacja” potrzebuje źródła i roku
 * z zakładki „Opis”): po komunikacie „uzupełnij pole X” od razu je widać.
 */
(function () {
    "use strict";

    window.bpp = window.bpp || {};

    window.bpp.pokazPole = function (pole) {
        if (typeof pole === "string") {
            pole = document.querySelector(pole);
        } else if (pole && pole.jquery) {
            pole = pole[0];
        }
        if (!pole) {
            return false;
        }
        if (window.grappelli && window.grappelli.showTabFor) {
            window.grappelli.showTabFor(pole);
        }
        for (var p = pole; p; p = p.parentElement) {
            if (p.classList && p.classList.contains("grp-closed")) {
                p.classList.remove("grp-closed");
                p.classList.add("grp-open");
            }
        }
        var wiersz = pole.closest(".grp-row, .form-row") || pole;
        if (window.bpp.scrollToVisible) {
            window.bpp.scrollToVisible(wiersz);
        } else {
            wiersz.scrollIntoView({block: "center"});
        }
        // Pole z select2 (autocomplete) — kursor w widżecie, nie w ukrytym
        // <select>.
        var cel = pole;
        var obok = pole.nextElementSibling;
        if (obok && obok.classList.contains("select2")) {
            cel = obok.querySelector(".select2-selection") || pole;
        }
        try {
            cel.focus({preventScroll: true});
        } catch (blad_focus) {
            cel.focus(); // stare przeglądarki bez opcji preventScroll
        }
        return true;
    };
})();
