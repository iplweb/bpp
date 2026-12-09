/*
 * Strona pracy, układ „mono” (browse/praca_tabela_mono.html): lista autorów
 * skrócona/pełna, powiązane rekordy z wyszukiwaniem.
 */
(function ($) {
    $(document).ready(function () {
        // Lista autorów: przełączanie widoku skróconego <-> pełnego.
        document.querySelectorAll('[data-toggle-authors]').forEach(function (btn) {
            btn.addEventListener('click', function () {
                var section = btn.closest('.praca-mono__authors-section');
                if (!section) { return; }
                var collapsed = section.querySelector('[data-authors-collapsed]');
                var full = section.querySelector('[data-authors-full]');
                var showFull = btn.getAttribute('data-toggle-authors') === 'show';
                if (collapsed) { collapsed.hidden = showFull; }
                if (full) { full.hidden = !showFull; }
                // aria-expanded musi odzwierciedlać stan na obu przyciskach.
                section.querySelectorAll('[data-toggle-authors]').forEach(
                    function (b) {
                        b.setAttribute('aria-expanded', showFull ? 'true' : 'false');
                    });
                // Przenieś fokus do nowo-widocznego bloku (klawiatura/SR nie
                // mogą zostać na przycisku, który właśnie zniknął).
                if (showFull) {
                    // Fokus na kontener pełnej listy (tabindex=-1), od góry —
                    // NIE na przycisk "Zwiń", który jest na samym dole.
                    if (full && full.focus) { full.focus(); }
                } else {
                    var pokazBtn = collapsed
                        && collapsed.querySelector('[data-toggle-authors]');
                    if (pokazBtn) { pokazBtn.focus(); }
                    if (window.bpp && window.bpp.scrollToVisible) {
                        window.bpp.scrollToVisible(section);
                    }
                }
            });
        });

        // Dymki z afiliacją autora (FD#671). Mysz działa przez CSS (:hover);
        // tu dotyk, fokus z klawiatury, Escape i powrót przyciskiem „wstecz”.
        (function () {
            var tipy = document.querySelectorAll('[data-author-tip]');
            if (!tipy.length) { return; }
            var OTWARTY = 'author-tip--otwarty';
            var ZAMKNIETY = 'author-tip--zamkniety';
            var FOKUS = 'author-tip--fokus';
            var ostatniDotyk = false;
            // Czy ostatnio użyto myszy/dotyku (a nie klawiatury) — fokus
            // po kliknięciu nie pokazuje dymka.
            var wskaznik = false;
            document.addEventListener('keydown', function () {
                wskaznik = false;
            }, true);

            // Powrót „wstecz” (bfcache) przywraca stronę z fokusem na
            // klikniętym nazwisku i otwartymi dymkami — chowamy wszystko.
            function schowajWszystkie() {
                tipy.forEach(function (t) {
                    t.classList.remove(OTWARTY);
                    t.classList.remove(FOKUS);
                });
                var aktywny = document.activeElement;
                if (aktywny && aktywny.closest &&
                        aktywny.closest('[data-author-tip]')) {
                    aktywny.blur();
                }
            }
            window.addEventListener('pagehide', schowajWszystkie);
            window.addEventListener('pageshow', schowajWszystkie);

            function zamknijWszystkie(oprocz) {
                tipy.forEach(function (t) {
                    if (t !== oprocz) { t.classList.remove(OTWARTY); }
                });
            }

            document.addEventListener('pointerdown', function (e) {
                wskaznik = true;
                ostatniDotyk = e.pointerType === 'touch';
                var tip = e.target.closest && e.target.closest('[data-author-tip]');
                zamknijWszystkie(tip);
            }, true);

            // Escape chowa widoczne dymki bez ruszania myszą ani fokusem
            // (WCAG 1.4.13); wracają po ponownym najechaniu / fokusie.
            document.addEventListener('keydown', function (e) {
                if (e.key !== 'Escape' && e.key !== 'Esc') { return; }
                tipy.forEach(function (t) {
                    t.classList.remove(OTWARTY);
                    t.classList.add(ZAMKNIETY);
                });
            });

            tipy.forEach(function (tip) {
                // Dotyk: pierwsze stuknięcie w nazwisko pokazuje dymek,
                // drugie przechodzi na stronę autora (jeśli jest link).
                tip.addEventListener('click', function (e) {
                    if (!ostatniDotyk || e.target.closest('.author-tip__dymek')) {
                        return;
                    }
                    if (!tip.classList.contains(OTWARTY)) {
                        e.preventDefault();
                        tip.classList.remove(ZAMKNIETY);
                        tip.classList.add(OTWARTY);
                        dopasuj();
                    }
                });
                // Dymek przy nazwisku blisko prawej krawędzi ekranu
                // przesuwamy w lewo, żeby nie wychodził poza okno.
                function dopasuj() {
                    var dymek = tip.querySelector('.author-tip__dymek');
                    if (!dymek) { return; }
                    dymek.style.left = '';
                    window.requestAnimationFrame(function () {
                        var r = dymek.getBoundingClientRect();
                        var nadmiar = r.right
                            - document.documentElement.clientWidth + 8;
                        if (r.width && nadmiar > 0) {
                            dymek.style.left = (-nadmiar) + 'px';
                        }
                    });
                }
                function odmroz() {
                    tip.classList.remove(ZAMKNIETY);
                    dopasuj();
                }
                // Ponowne najechanie / wejście fokusem znów pokazuje dymek.
                tip.addEventListener('mouseenter', odmroz);
                tip.addEventListener('focusin', function () {
                    if (wskaznik) { return; }
                    tip.classList.add(FOKUS);
                    odmroz();
                });
                tip.addEventListener('focusout', function (e) {
                    if (!tip.contains(e.relatedTarget)) {
                        tip.classList.remove(FOKUS);
                    }
                });
            });
        })();

        // Opis bibliograficzny: 1. klik/Enter rozwija, kolejny kopiuje.
        (function () {
            var bib = document.getElementById('bibliographic-description');
            if (!bib) { return; }

            // Klawiatura: Enter/Spacja działa jak kliknięcie (kontener ma
            // role="button"). Dotyczy też krótkich opisów (kopiowanie).
            bib.addEventListener('keydown', function (e) {
                if (e.key === 'Enter' || e.key === ' ' || e.key === 'Spacebar') {
                    e.preventDefault();
                    bib.click();
                }
            });

            var textEl = bib.querySelector('.praca-mono__biblio-text');
            if (!textEl) { return; }
            var hint = bib.parentElement
                ? bib.parentElement.querySelector('.praca-mono__biblio-hint')
                : null;
            var CLAMP = 'praca-mono__biblio-text--clamped';
            textEl.classList.add(CLAMP);
            if (textEl.scrollHeight <= textEl.clientHeight + 2) {
                // Mieści się — bez clampowania; klik kopiuje jak zwykle.
                textEl.classList.remove(CLAMP);
                return;
            }
            // Treść się nie mieści: pierwszy klik rozwija, drugi kopiuje.
            if (hint) {
                hint.textContent = 'Kliknij aby rozwinąć, ponownie aby skopiować';
            }
            bib.addEventListener('click', function (e) {
                if (textEl.classList.contains(CLAMP)) {
                    textEl.classList.remove(CLAMP);
                    if (hint) {
                        hint.textContent = 'Kliknij aby skopiować do schowka';
                    }
                    // Pierwszy klik tylko rozwija — nie kopiuj.
                    e.stopPropagation();
                }
            });
        })();

        // Related records search functionality
        $('.related-records-search').each(function() {
            var searchInput = $(this);
            var list = searchInput.siblings('.related-records-list');
            var countDisplay = searchInput.siblings('.related-records-count');

            // Filtrujemy i podświetlamy POZYCJE WYRENDEROWANE PRZEZ SERWER
            // (kopie węzłów), bez składania HTML-a w przeglądarce: opis
            // rekordu niesie <b>/<i>/<sub> i <span lang> (WCAG 3.1.2), a
            // podświetlenie <mark> wstawiamy tylko w węzły tekstowe — nigdy
            // w środek znacznika czy atrybutu. Dopasowanie po textContent,
            // czyli po samej treści, bez nazw znaczników ("span", "lang").
            var oryginaly = list.children('li').map(function () {
                return this.cloneNode(true);
            }).get();
            var totalCount = oryginaly.length;

            // Initial count display
            updateCount(totalCount, totalCount);

            searchInput.on('input', function() {
                var searchTerm = $(this).val().toLowerCase().trim();
                var widoczne = oryginaly.filter(function (li) {
                    return searchTerm === ''
                        || li.textContent.toLowerCase().indexOf(searchTerm) !== -1;
                });
                list.empty();
                widoczne.forEach(function (li) {
                    var kopia = li.cloneNode(true);
                    if (searchTerm) {
                        podswietl(kopia, searchTerm);
                    }
                    list.append(kopia);
                });
                updateCount(widoczne.length, totalCount);
            });

            // Owija trafienia (bez rozróżniania wielkości liter) w
            // <mark class="bpp-highlight"> — wyłącznie w węzłach tekstowych.
            function podswietl(element, fraza) {
                var spacer = document.createTreeWalker(
                    element, NodeFilter.SHOW_TEXT);
                var wezly = [];
                while (spacer.nextNode()) {
                    wezly.push(spacer.currentNode);
                }
                wezly.forEach(function (wezel) {
                    var tekst = wezel.nodeValue;
                    var male = tekst.toLowerCase();
                    var poz = male.indexOf(fraza);
                    if (poz === -1) {
                        return;
                    }
                    var fragment = document.createDocumentFragment();
                    var start = 0;
                    while (poz !== -1) {
                        fragment.appendChild(document.createTextNode(
                            tekst.slice(start, poz)));
                        var mark = document.createElement('mark');
                        mark.className = 'bpp-highlight';
                        mark.textContent = tekst.slice(poz, poz + fraza.length);
                        fragment.appendChild(mark);
                        start = poz + fraza.length;
                        poz = male.indexOf(fraza, start);
                    }
                    fragment.appendChild(document.createTextNode(tekst.slice(start)));
                    wezel.parentNode.replaceChild(fragment, wezel);
                });
            }

            function updateCount(visible, total) {
                if (visible === total) {
                    countDisplay.text('Wszystkie rekordy (' + total + ')');
                } else {
                    countDisplay.text('Znaleziono ' + visible + ' z ' + total + ' rekordów');
                }
            }
        });
    });
})(jQuery || django.jQuery || $);

// Event delegation for copy text (data-copy-text)
document.addEventListener('click', function(e) {
    var target = e.target.closest('[data-copy-text]');
    if (!target) return;

    var text = target.dataset.copyText;
    copyTextToClipboard(text, target);
    e.preventDefault();
});

// Event delegation for copy content (data-copy-content)
document.addEventListener('click', function(e) {
    var target = e.target.closest('[data-copy-content]');
    if (!target) return;

    var textContent = target.innerText || target.textContent;
    var feedbackDiv = document.getElementById('copy-biblio-feedback');
    copyTextToClipboard(textContent, null, feedbackDiv);
});

// Helper function for clipboard operations
function copyTextToClipboard(text, button, feedbackDiv) {
    if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(text).then(function() {
            showCopyFeedback(button, feedbackDiv);
        }, function(err) {
            fallbackCopy(text, button, feedbackDiv);
        });
    } else {
        fallbackCopy(text, button, feedbackDiv);
    }
}

function fallbackCopy(text, button, feedbackDiv) {
    var textarea = document.createElement('textarea');
    textarea.value = text;
    textarea.style.position = 'fixed';
    textarea.style.opacity = '0';
    document.body.appendChild(textarea);
    textarea.select();

    try {
        document.execCommand('copy');
        showCopyFeedback(button, feedbackDiv);
    } catch (err) {
        alert('Nie można skopiować do schowka.');
    }

    document.body.removeChild(textarea);
}

function showCopyFeedback(button, feedbackDiv) {
    if (button) {
        button.classList.add('copied');
        // Store original icon element
        var originalIcon = button.querySelector('i');
        var originalClass = originalIcon ? originalIcon.className : '';
        // Change to check icon
        if (originalIcon) {
            originalIcon.className = 'fi-check';
        }
        setTimeout(function() {
            button.classList.remove('copied');
            // Restore original icon
            if (originalIcon) {
                originalIcon.className = originalClass;
            }
        }, 2000);
    }
    if (feedbackDiv) {
        feedbackDiv.style.display = 'block';
        setTimeout(function() {
            feedbackDiv.style.display = 'none';
        }, 2000);
    }
}
