/**
 * Podpowiedzi słów kluczowych w polu z listą słów (data-podpowiedzi-slow).
 *
 * Pole pozostaje zwykłym tekstem: podpowiadamy do słowa, w którym stoi kursor,
 * a wybór podmienia tylko to słowo. Zasada podziału jak w Pythonie
 * (bpp.slowa_kluczowe.ListaSlowFormField): jest średnik — dzielimy tylko po
 * nim, inaczej po przecinku.
 */
(function () {
    'use strict';

    function rozbierz(pole) {
        var tekst = pole.value;
        var separator = tekst.indexOf(';') >= 0 ? ';' : ',';
        var przedKursorem = tekst.slice(0, pole.selectionStart).split(separator);
        return {
            separator: separator,
            slowa: tekst.split(separator).map(function (s) { return s.trim(); }),
            numer: przedKursorem.length - 1,
            szukane: przedKursorem[przedKursorem.length - 1].trim()
        };
    }

    function wstaw(pole, slowo) {
        var stan = rozbierz(pole);
        stan.slowa[stan.numer] = slowo;
        // Słowo z przecinkiem wymusza średniki w całej liście.
        var separator = slowo.indexOf(',') >= 0 ? ';' : stan.separator;
        var przed = stan.slowa.slice(0, stan.numer + 1).filter(Boolean);
        var po = stan.slowa.slice(stan.numer + 1).filter(Boolean);
        var poczatek = przed.join(separator + ' ') + separator + ' ';
        pole.value = poczatek + po.join(separator + ' ');
        pole.setSelectionRange(poczatek.length, poczatek.length);
        pole.dispatchEvent(new Event('change', {bubbles: true}));
    }

    function podlacz($, pole) {
        $(pole).autocomplete({
            delay: 250,
            minLength: 0,
            // przy dolnej krawędzi okna lista otwiera się nad polem
            position: {my: 'left top', at: 'left bottom', collision: 'flip'},
            source: function (zadanie, odpowiedz) {
                var stan = rozbierz(pole);
                if (stan.szukane.length < 2) {
                    odpowiedz([]);
                    return;
                }
                $.getJSON(pole.dataset.podpowiedziSlow, {q: stan.szukane})
                    .done(function (dane) {
                        odpowiedz(dane.slowa.filter(function (slowo) {
                            return stan.slowa.indexOf(slowo) < 0;
                        }));
                    })
                    .fail(function (xhr) {
                        console.warn('Podpowiedzi słów kluczowych: błąd', xhr.status);
                        odpowiedz([]);
                    });
            },
            focus: function () {
                return false; // strzałki nie podmieniają całej listy
            },
            select: function (zdarzenie, ui) {
                wstaw(pole, ui.item.value);
                return false;
            }
        });
    }

    document.addEventListener('DOMContentLoaded', function () {
        var $ = window.grp && window.grp.jQuery;
        if (!$ || !$.fn.autocomplete) {
            return; // poza panelem redagowania zostaje zwykłe pole
        }
        document.querySelectorAll('input[data-podpowiedzi-slow]')
            .forEach(function (pole) { podlacz($, pole); });
    });
})();
