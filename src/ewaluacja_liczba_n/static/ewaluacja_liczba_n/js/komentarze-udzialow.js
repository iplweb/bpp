/**
 * Udziały za całość (udzialy_za_calosc_list.html): komentarz z latami
 * i zaokrągleniami zamieniany na etykiety. Dawniej skrypt inline.
 */
document.addEventListener('DOMContentLoaded', function() {
    // Format komentarze - zamień tekst lat na labele
    document.querySelectorAll('.komentarz-content').forEach(function(element) {
        var komentarz = element.textContent;
        if (!komentarz) return;

        // Sprawdź czy komentarz zaczyna się od "Lata z danymi: "
        if (komentarz.startsWith('Lata z danymi: ')) {
            // Podziel komentarz na części (przed i po <br>)
            var parts = komentarz.split('<br>');
            var lataPart = parts[0].replace('Lata z danymi: ', '');

            // Wyciągnij lata (oddzielone przecinkami i spacjami)
            var lata = lataPart.split(',').map(function(rok) {
                return rok.trim();
            });

            // Tekst z komentarza (lata, nazwa dyscypliny) idzie do HTML-a
            // wyłącznie po zamianie znaków specjalnych na encje.
            function naEncje(tekst) {
                return String(tekst)
                    .replace(/&/g, '&amp;')
                    .replace(/</g, '&lt;')
                    .replace(/>/g, '&gt;')
                    .replace(/"/g, '&quot;')
                    .replace(/'/g, '&#39;');
            }

            // Utwórz HTML z labelami dla lat
            var html = '';
            lata.forEach(function(rok) {
                html += '<span class="year-label">' + naEncje(rok) + '</span>';
            });

            // Przetwórz resztę komentarza jeśli istnieje
            if (parts.length > 1) {
                for (var i = 1; i < parts.length; i++) {
                    var part = parts[i].trim();
                    if (!part) continue;

                    // Sprawdź czy to info o zaokrągleniu monografii
                    if (part.includes('Ilość udziałów za monografie zaokrąglona:')) {
                        var match = part.match(/(\d+\.\d+)\s*→\s*(\d+\.\d+)/);
                        if (match) {
                            var oldVal = parseFloat(match[1]).toFixed(2);
                            var newVal = parseFloat(match[2]).toFixed(2);
                            html += '<span class="rounded-label mono" title="Ilość udziałów za monografie zaokrąglona: ' +
                                    match[1] + ' → ' + match[2] + '">MONO ' + oldVal + ' → ' + newVal + '</span>';
                        }
                    }
                    // Sprawdź czy to info o zaokrągleniu ogólnym
                    else if (part.includes('Ilość udziałów zaokrąglona:')) {
                        var match = part.match(/(\d+\.\d+)\s*→\s*(\d+\.\d+)/);
                        if (match) {
                            var oldVal = parseFloat(match[1]).toFixed(2);
                            var newVal = parseFloat(match[2]).toFixed(2);
                            html += '<span class="rounded-label total" title="Ilość udziałów zaokrąglona: ' +
                                    match[1] + ' → ' + match[2] + '">UDZIAŁY ' + oldVal + ' → ' + newVal + '</span>';
                        }
                    }
                    // Sprawdź czy to info o redukcji udziałów
                    else if (part.includes('Ilość udziałów zredukowana:')) {
                        var match = part.match(/(\d+\.\d+)\s*→\s*(\d+\.\d+)/);
                        if (match) {
                            var oldVal = parseFloat(match[1]).toFixed(2);
                            var newVal = parseFloat(match[2]).toFixed(2);
                            html += '<span class="rounded-label reduced" title="Ilość udziałów zredukowana: ' +
                                    match[1] + ' → ' + match[2] + '">REDUKCJA ' + oldVal + ' → ' + newVal + '</span>';
                        }
                    }
                    // Sprawdź czy to info o redukcji udziałów za monografie
                    else if (part.includes('Ilość udziałów za monografie zredukowana:')) {
                        var match = part.match(/(\d+\.\d+)\s*→\s*(\d+\.\d+)/);
                        if (match) {
                            var oldVal = parseFloat(match[1]).toFixed(2);
                            var newVal = parseFloat(match[2]).toFixed(2);
                            html += '<span class="rounded-label mono-reduced" title="Ilość udziałów za monografie zredukowana: ' +
                                    match[1] + ' → ' + match[2] + '">MONO RED. ' + oldVal + ' → ' + newVal + '</span>';
                        }
                    }
                    // Sprawdź czy to info o bonusie za nieraportowaną dyscyplinę
                    else if (part.includes('+1 slot')) {
                        var matchBonus = part.match(/\+1 slot \(\+0\.5 monografie\):\s*(.+)/);
                        if (matchBonus) {
                            var dyscyplinaNazwa = naEncje(matchBonus[1].trim());
                            html += '<span class="rounded-label bonus" title="+1 slot (+0.5 monografie): ' +
                                    dyscyplinaNazwa + '">+1 SLOT: ' + dyscyplinaNazwa + '</span>';
                        }
                    }
                }
            }

            // xss-ok: tekst z komentarza przeszedł przez naEncje(), reszta to liczby
            element.innerHTML = html;
        }
    });
});
