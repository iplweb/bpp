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

            // Parse records data from data attribute
            var allRecords = [];
            try {
                allRecords = JSON.parse(list.attr('data-records') || '[]');
            } catch(e) {
                console.error('Failed to parse records data:', e);
                return;
            }

            var totalCount = allRecords.length;

            // Initial count display
            updateCount(totalCount, totalCount);

            searchInput.on('input', function() {
                var searchTerm = $(this).val().toLowerCase().trim();

                if (searchTerm === '') {
                    // Show all records
                    rebuildList(allRecords);
                    updateCount(totalCount, totalCount);
                } else {
                    // Filter records
                    //
                    // Filtrowanie po tekscie BEZ znacznikow HTML — opis
                    // niesie <b>/<i> oraz <span lang> (WCAG 3.1.2), a
                    // dopasowanie na surowym record.text.indexOf() zna-
                    // lazloby fraze "span"/"lang" w KAZDYM rekordzie z
                    // tytulem obcojezycznym (falszywie pozytywne trafie-
                    // nie, bez zadnego podswietlenia na liscie). Modul:
                    // related-records-highlight.js (bppStripTags).
                    var filtered = allRecords.filter(function(record) {
                        var haystack = window.bppStripTags(record.text).toLowerCase();
                        return haystack.indexOf(searchTerm) !== -1;
                    });

                    // Rebuild list with filtered records and highlighting
                    rebuildList(filtered, searchTerm);
                    updateCount(filtered.length, totalCount);
                }
            });

            // Opis rekordu niesie zamierzony markup (<b>, <i>, <sub>,
            // <span lang>, <mark> z podświetlenia). Zamiast .html() budujemy
            // węzły z białej listy: DOMParser tworzy dokument bezczynny (nic
            // się nie wykonuje), a do strony trafiają wyłącznie nowe elementy
            // z dozwolonych znaczników i atrybutów oraz węzły tekstowe.
            var DOZWOLONE_ZNACZNIKI = {
                B: 1, I: 1, EM: 1, STRONG: 1, SUB: 1, SUP: 1, U: 1,
                SMALL: 1, SPAN: 1, MARK: 1, BR: 1
            };
            var DOZWOLONE_ATRYBUTY = {lang: 1, 'class': 1};
            // Te znaczniki pomijamy razem z treścią (kod, nie tekst opisu).
            var POMIJANE_Z_TRESCIA = {SCRIPT: 1, STYLE: 1, TEMPLATE: 1, NOSCRIPT: 1};

            function kopiujBezpiecznie(zrodlo, cel) {
                zrodlo.childNodes.forEach(function (wezel) {
                    if (wezel.nodeType === Node.TEXT_NODE) {
                        cel.appendChild(document.createTextNode(wezel.nodeValue));
                    } else if (wezel.nodeType === Node.ELEMENT_NODE) {
                        if (DOZWOLONE_ZNACZNIKI[wezel.tagName]) {
                            var nowy = document.createElement(wezel.tagName);
                            Array.prototype.forEach.call(wezel.attributes, function (at) {
                                if (DOZWOLONE_ATRYBUTY[at.name]) {
                                    nowy.setAttribute(at.name, at.value);
                                }
                            });
                            kopiujBezpiecznie(wezel, nowy);
                            cel.appendChild(nowy);
                        } else if (!POMIJANE_Z_TRESCIA[wezel.tagName]) {
                            // Nieznany znacznik: zostaje sama treść.
                            kopiujBezpiecznie(wezel, cel);
                        }
                    }
                });
            }

            function opisJakoWezly(html) {
                var dokument = new DOMParser().parseFromString(
                    String(html || ''), 'text/html');
                var fragment = document.createDocumentFragment();
                kopiujBezpiecznie(dokument.body, fragment);
                return fragment;
            }

            function rebuildList(records, searchTerm) {
                // Clear list
                list.empty();

                // Add each record
                records.forEach(function(record) {
                    var text = record.text;

                    // Podswietlanie omijajace znaczniki HTML — opis
                    // niesie <b>/<i> oraz <span lang> (WCAG 3.1.2),
                    // a regex na calym stringu wstawialby <mark>
                    // w srodek atrybutu. Modul: related-records-highlight.js
                    if (searchTerm) {
                        text = window.bppHighlightOutsideTags(text, searchTerm);
                    }

                    var li = $('<li style="margin-bottom: 8px;"></li>');
                    var a = document.createElement('a');
                    var adres = String(record.url || '');
                    // Tylko adresy względne z tej strony (get_absolute_url).
                    if (adres.charAt(0) === '/' && adres.charAt(1) !== '/') {
                        a.setAttribute('href', adres);
                    }
                    a.appendChild(opisJakoWezly(text));
                    li.append(a);
                    list.append(li);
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
