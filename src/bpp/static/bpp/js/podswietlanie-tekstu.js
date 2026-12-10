/**
 * Podświetlanie frazy w gotowym drzewie DOM — wyłącznie w węzłach
 * tekstowych.
 *
 * Używają go wyszukiwarka rekordów powiązanych (praca-mono.js) i globalna
 * wyszukiwarka (global-search.js). Nie składamy HTML-a z napisów: opisy
 * niosą <b>/<i>/<sub> i <span lang> (WCAG 3.1.2), a encje (&amp;) są w DOM
 * zwykłym tekstem, więc fraza nie trafi w nazwę znacznika, atrybut ani
 * encję. Podświetlenie powstaje przez createElement + textContent.
 *
 * Porównanie bez rozróżniania wielkości liter. toLowerCase() potrafi
 * zmienić długość napisu („İ” → „i̇”, dwie jednostki UTF-16), więc indeksu
 * znalezionego w napisie po zmianie NIE wolno stosować wprost do oryginału.
 * Budujemy mapę: pozycja w napisie małymi literami → pozycja w oryginale.
 *
 * Grecka sigma ma dwie małe postacie: „σ” i końcową „ς”, a toLowerCase()
 * pojedynczej „Σ” daje zawsze „σ”. Obie małe postacie sprowadzamy do „σ”
 * (ta sama długość, mapa pozycji się nie zmienia), więc „λογος” znajduje
 * „ΛΟΓΟΣ” i odwrotnie.
 */
(function (window) {
    'use strict';

    // Zamienia tekst na małe litery znak po znaku (po punktach kodowych)
    // i zapamiętuje, z której pozycji oryginału pochodzi każda jednostka
    // wyniku. mapa[k] = indeks w oryginale; mapa[male.length] = długość.
    function maleZMapa(tekst) {
        var male = '';
        var mapa = [];
        var i = 0;
        while (i < tekst.length) {
            var kod = tekst.codePointAt(i);
            var znak = String.fromCodePoint(kod);
            var maly = znak.toLowerCase().replace(/\u03c2/g, '\u03c3');
            for (var k = 0; k < maly.length; k++) {
                mapa.push(i);
            }
            male += maly;
            i += znak.length;
        }
        mapa.push(tekst.length);
        return { male: male, mapa: mapa };
    }

    function normalizuj(fraza) {
        return maleZMapa(String(fraza || '')).male;
    }

    // Czy tekst zawiera frazę (bez rozróżniania wielkości liter).
    function zawiera(tekst, fraza) {
        var f = normalizuj(fraza);
        return f === '' || maleZMapa(String(tekst || '')).male.indexOf(f) !== -1;
    }

    // Zakresy [poczatek, koniec) trafień frazy w ORYGINALNYM tekście.
    function trafienia(tekst, fraza) {
        var f = normalizuj(fraza);
        var wynik = [];
        if (!f) {
            return wynik;
        }
        var m = maleZMapa(tekst);
        var poz = m.male.indexOf(f);
        while (poz !== -1) {
            var poczatek = m.mapa[poz];
            var koniecMale = poz + f.length;
            // Koniec: pierwsza pozycja oryginału po ostatnim dopasowanym
            // znaku (znak rozwinięty przez toLowerCase bierzemy w całości).
            var koniec = m.mapa[koniecMale];
            if (koniecMale > 0 && m.mapa[koniecMale - 1] === koniec) {
                koniec = koniec + String.fromCodePoint(
                    tekst.codePointAt(koniec)).length;
            }
            if (koniec > poczatek) {
                wynik.push([poczatek, koniec]);
            }
            poz = m.male.indexOf(f, koniecMale);
        }
        return wynik;
    }

    /**
     * Owija trafienia frazy w elemencie w <znacznik class="klasa">.
     * Zmienia tylko węzły tekstowe; znaczniki i atrybuty zostają nietknięte.
     */
    function podswietl(element, fraza, klasa, znacznik) {
        var dokument = element.ownerDocument;
        var spacer = dokument.createTreeWalker(element, 4 /* SHOW_TEXT */);
        var wezly = [];
        while (spacer.nextNode()) {
            wezly.push(spacer.currentNode);
        }
        wezly.forEach(function (wezel) {
            var tekst = wezel.nodeValue;
            var zakresy = trafienia(tekst, fraza);
            if (!zakresy.length) {
                return;
            }
            var fragment = dokument.createDocumentFragment();
            var start = 0;
            zakresy.forEach(function (zakres) {
                fragment.appendChild(dokument.createTextNode(
                    tekst.slice(start, zakres[0])));
                var el = dokument.createElement(znacznik || 'mark');
                el.className = klasa;
                el.textContent = tekst.slice(zakres[0], zakres[1]);
                fragment.appendChild(el);
                start = zakres[1];
            });
            fragment.appendChild(dokument.createTextNode(tekst.slice(start)));
            wezel.parentNode.replaceChild(fragment, wezel);
        });
    }

    window.bppPodswietlanie = {
        zawiera: zawiera,
        trafienia: trafienia,
        podswietl: podswietl
    };
})(window);
