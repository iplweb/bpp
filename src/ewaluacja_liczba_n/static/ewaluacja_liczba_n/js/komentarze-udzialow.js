/**
 * Udziały za całość (udzialy_za_calosc_list.html): komentarz z latami
 * i zaokrągleniami zamieniany na etykiety. Dawniej skrypt inline.
 *
 * Etykiety budujemy jako węzły DOM (textContent, title) — tekst komentarza
 * nigdy nie jest interpretowany jako HTML.
 */
document.addEventListener('DOMContentLoaded', function() {
    var ZMIANA = /(\d+\.\d+)\s*→\s*(\d+\.\d+)/;

    function etykieta(klasa, tytul, tekst) {
        var span = document.createElement('span');
        span.className = klasa;
        if (tytul) {
            span.title = tytul;
        }
        span.textContent = tekst;
        return span;
    }

    // Etykieta zmiany wartości: „<prefiks> 1.00 → 2.00”.
    function etykietaZmiany(part, klasa, opis, prefiks) {
        var match = part.match(ZMIANA);
        if (!match) {
            return null;
        }
        var oldVal = parseFloat(match[1]).toFixed(2);
        var newVal = parseFloat(match[2]).toFixed(2);
        return etykieta(
            klasa,
            opis + ': ' + match[1] + ' → ' + match[2],
            prefiks + ' ' + oldVal + ' → ' + newVal
        );
    }

    // Ta sama kolejność sprawdzania co w dawnym skrypcie.
    var REGULY = [
        ['Ilość udziałów za monografie zaokrąglona:', 'rounded-label mono',
            'Ilość udziałów za monografie zaokrąglona', 'MONO'],
        ['Ilość udziałów zaokrąglona:', 'rounded-label total',
            'Ilość udziałów zaokrąglona', 'UDZIAŁY'],
        ['Ilość udziałów zredukowana:', 'rounded-label reduced',
            'Ilość udziałów zredukowana', 'REDUKCJA'],
        ['Ilość udziałów za monografie zredukowana:', 'rounded-label mono-reduced',
            'Ilość udziałów za monografie zredukowana', 'MONO RED.'],
    ];

    function etykietaCzesci(part) {
        for (var r = 0; r < REGULY.length; r++) {
            if (part.includes(REGULY[r][0])) {
                return etykietaZmiany(part, REGULY[r][1], REGULY[r][2], REGULY[r][3]);
            }
        }
        if (part.includes('+1 slot')) {
            var matchBonus = part.match(/\+1 slot \(\+0\.5 monografie\):\s*(.+)/);
            if (matchBonus) {
                var nazwa = matchBonus[1].trim();
                return etykieta(
                    'rounded-label bonus',
                    '+1 slot (+0.5 monografie): ' + nazwa,
                    '+1 SLOT: ' + nazwa
                );
            }
        }
        return null;
    }

    // Format komentarze - zamień tekst lat na labele
    document.querySelectorAll('.komentarz-content').forEach(function(element) {
        var komentarz = element.textContent;
        if (!komentarz) return;

        // Sprawdź czy komentarz zaczyna się od "Lata z danymi: "
        if (!komentarz.startsWith('Lata z danymi: ')) return;

        // Podziel komentarz na części (przed i po <br>)
        var parts = komentarz.split('<br>');
        var lataPart = parts[0].replace('Lata z danymi: ', '');

        var wezly = [];
        lataPart.split(',').forEach(function(rok) {
            wezly.push(etykieta('year-label', null, rok.trim()));
        });

        for (var i = 1; i < parts.length; i++) {
            var part = parts[i].trim();
            if (!part) continue;
            var wezel = etykietaCzesci(part);
            if (wezel) {
                wezly.push(wezel);
            }
        }

        element.replaceChildren.apply(element, wezly);
    });
});
