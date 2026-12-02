/*
 * Listy wyboru (django-autocomplete-light): „Utwórz «…»” wysyła POST po każdym
 * kliknięciu, a lista zamyka się dopiero po odpowiedzi — podwójne kliknięcie
 * tworzyło rekord dwa razy. Dopóki trwa POST z listy (i chwilę po udanym), drugi
 * na ten sam adres z tym samym tekstem jest anulowany; po błędzie można
 * próbować od razu.
 */
document.addEventListener("dal-init-function", function () {
    "use strict";

    var $ = window.django.jQuery; // to samo jQuery, którego używa DAL
    if ($.bppBlokadaTworzenia) {
        return;
    }
    $.bppBlokadaTworzenia = true;

    var wToku = new Set();

    $.ajaxPrefilter(function (opcje, oryginalne, jqXHR) {
        var dane = oryginalne.data;
        if ((opcje.type || "").toUpperCase() !== "POST" ||
            !dane || typeof dane.text !== "string" || !("forward" in dane)) {
            return; // to nie jest tworzenie z listy DAL
        }
        var klucz = JSON.stringify([opcje.url, dane.text]);
        if (wToku.has(klucz)) {
            jqXHR.abort();
            return;
        }
        wToku.add(klucz);
        // Po sukcesie lista zamyka się z opóźnieniem — drugi klik potrafi
        // trafić w nią już po szybkiej odpowiedzi.
        jqXHR.done(function () {
            window.setTimeout(function () { wToku.delete(klucz); }, 1000);
        }).fail(function () {
            wToku.delete(klucz);
        });
    });
});
