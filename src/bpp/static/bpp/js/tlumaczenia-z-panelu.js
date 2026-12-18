// Tłumaczenia tekstów JS wpisane w panelu (bpp.Tlumaczenie, FD 669).
// Dane wstawia tag {% tlumaczenia_z_panelu_js %} jako JSON; tu dopisujemy
// je do katalogu django (z jsi18n-en.js), z pierwszeństwem przed nim.
'use strict';
(function () {
    const element = document.getElementById('bpp-tlumaczenia-z-panelu');
    if (!element || !window.django) {
        return;
    }
    const katalog = window.django.catalog || (window.django.catalog = {});
    const dane = JSON.parse(element.textContent);
    Object.keys(dane).forEach(function (tekst) {
        const wartosc = dane[tekst];
        if (typeof wartosc === 'string' && Array.isArray(katalog[tekst])) {
            // Wpis z liczbą mnogą, a w panelu tylko forma pojedyncza.
            katalog[tekst] = [wartosc].concat(katalog[tekst].slice(1));
        } else {
            katalog[tekst] = wartosc;
        }
    });
}());
