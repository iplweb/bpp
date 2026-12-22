// Krok „Autorzy” kreatora importu: tabela autorów i modal edycji autora.
// Przeniesione ze skryptu inline fragmentu HTMX step_authors.html (CSP bez
// 'unsafe-inline'). Uruchamia je importerNaFragmencie (kreator.js); teksty
// i adresy z atrybutów data-* tabeli i modala.
(function() {
    // ===== DataTables =====
    // 3=dopasowanie, 5=jednostka, 6=dyscyplina, 7=źródło
    importerNaFragmencie('#authors-table', 'tabelaAutorzy', function(tabela) {
        importerTabelaAutorow(tabela, 1, [3, 5, 6, 7]);
    });

    importerNaFragmencie('#author-edit-modal', 'modalAutora', function(modalEl) {
        // ===== Modal edycji autora =====
        // Foundation Reveal moves the modal into a
        // .reveal-overlay appended to <body>. When HTMX
        // replaces #importer-wizard, the old modal
        // survives outside the swap — creating duplicate
        // IDs on next load. Remove stale overlay+modal.
        // Do NOT call _destroy() — it moves the modal
        // back to <body> as an orphan before removing
        // the overlay, leaving a stale element behind.
        $('body > .reveal-overlay').each(function() {
            if ($(this).find('#author-edit-modal').length) {
                $(this).remove();
            }
        });
        // Safety net: remove any orphaned modal at body
        // level (e.g. if _destroy was called elsewhere)
        $('body > #author-edit-modal').remove();
        // Clean up global state left by old Reveal
        $('body').removeClass('is-reveal-open');

        var $modal = $(modalEl);
        // Teksty (z tłumaczeniem) i język z atrybutów data-* modala.
        var jezyk = $modal.attr('data-jezyk');
        function tekst(klucz) {
            return modalEl.dataset[klucz] || '';
        }

        // Inicjalizuj Foundation Reveal na nowym elemencie
        // (wymagane po wstawieniu przez HTMX — Foundation
        // nie auto-odkrywa nowych data-reveal elementów)
        if ($modal.length && !$modal.data('zfPlugin')) {
            new Foundation.Reveal($modal);
        }

        var rok = $('#modal-dyscyplina-select').data('rok');

        // Podstawia wartości w miejsce ``{nazwa}`` w przetłumaczonym tekście.
        function podstaw(tekst, wartosci) {
            return tekst.replace(/\{(\w+)\}/g, function(calosc, klucz) {
                var w = wartosci[klucz];
                return w == null ? '' : String(w);
            });
        }

        // Zaznaczona opcja selecta z nazwą wstawioną jako tekst. Nazwy
        // autorów i jednostek pochodzą z danych (atrybuty data-*, JSON)
        // i po odkodowaniu nie mogą trafić do HTML-a strony. Nazwy czytamy
        // przez .attr(), bo .data() zamienia napisy typu „[…]” na obiekty.
        function opcjaWybrana(tekst, wartosc) {
            return new Option(
                tekst == null ? '' : String(tekst),
                wartosc == null ? '' : String(wartosc),
                true, true
            );
        }
        var modalInitialized = false;

        function initModalSelect2() {
            if (modalInitialized) return;
            modalInitialized = true;

            var $autor = $('#modal-autor-select');
            $autor.select2({
                dropdownParent: $('body'),
                ajax: {
                    url: $autor.data('url'),
                    dataType: 'json',
                    delay: 300,
                    data: function(params) {
                        // Numer strony: bez niego przewijanie dociągało w kółko stronę 1.
                        return {q: params.term, page: params.page};
                    },
                    processResults: function(data) {
                        return data;
                    }
                },
                minimumInputLength: 2,
                placeholder: tekst('szukajAutora'),
                allowClear: true,
                language: jezyk
            });

            var $jednostka = $('#modal-jednostka-select');
            $jednostka.select2({
                dropdownParent: $('body'),
                ajax: {
                    url: $jednostka.data('url'),
                    dataType: 'json',
                    delay: 300,
                    data: function(params) {
                        // Numer strony: bez niego przewijanie dociągało w kółko stronę 1.
                        return {q: params.term, page: params.page};
                    },
                    processResults: function(data) {
                        return data;
                    }
                },
                minimumInputLength: 2,
                placeholder: tekst('szukajJednostki'),
                allowClear: true,
                language: jezyk
            });

            var $dyscyplina = $('#modal-dyscyplina-select');
            $dyscyplina.select2({
                dropdownParent: $('body'),
                placeholder: tekst('wybierzDyscypline'),
                allowClear: true,
                language: jezyk
            });

            // When autor changes: auto-fill jednostka + dyscyplina.
            // Listę dyscyplin przeładowuje loadModalDyscypliny() (handler
            // 'change.modalLinks' niżej) — drugie, równoległe ładowanie tutaj
            // dublowało opcje (FD#620).
            $autor.on('change', function() {
                var autorId = $(this).val();
                if (!autorId) {
                    $jednostka.val(null)
                        .trigger('change.select2');
                    return;
                }
                $.ajax({
                    url: '/bpp/api/'
                        + 'ostatnia-jednostka-i-dyscyplina/',
                    method: 'POST',
                    data: {
                        autor_id: autorId,
                        rok: rok,
                        csrfmiddlewaretoken: $modal.find(
                            '[name=csrfmiddlewaretoken]'
                        ).val()
                    }
                }).done(function(data) {
                    if (data.status !== 'ok') return;
                    if (data.jednostka_id) {
                        var $j = $('#modal-jednostka-select');
                        if (!$j.find('option').filter(function() {
                            return this.value === String(data.jednostka_id);
                        }).length) {
                            $j.append(new Option(
                                data.nazwa, data.jednostka_id
                            ));
                        }
                        $j.val(data.jednostka_id)
                            .trigger('change');
                    }
                    if (data.dyscyplina_id) {
                        var $d = $('#modal-dyscyplina-select');
                        if (!$d.find('option').filter(function() {
                            return this.value === String(data.dyscyplina_id);
                        }).length) {
                            $d.append(new Option(
                                data.dyscyplina_nazwa, data.dyscyplina_id
                            ));
                        }
                        $d.val(data.dyscyplina_id)
                            .trigger('change');
                    }
                });
            });
        }

        // Stop ORCID button clicks from opening modal
        $(document).off(
            'click.authorModal',
            '.author-row-clickable form'
        );
        $(document).on(
            'click.authorModal',
            '.author-row-clickable form',
            function(e) { e.stopPropagation(); }
        );

        // Render linków do wybranego autora BPP (admin/BPP/PBN/ORCID).
        function renderAuthorLinks(info) {
            var $links = $('#modal-author-links');
            $links.empty();
            if (!info || !info.pk) return;
            function link(href, tekst) {
                $links.append(
                    $('<a target="_blank"></a>').attr('href', href).text(tekst)
                );
            }
            var pk = encodeURIComponent(info.pk);
            link('/admin/bpp/autor/' + pk + '/change/', tekst('linkRedagowanie'));
            var slugPart = encodeURIComponent(info.slug || info.pk);
            link('/bpp/autor/' + slugPart + '/', tekst('linkStronaAutora'));
            if (info.orcid) {
                link(
                    'https://orcid.org/' + encodeURIComponent(info.orcid),
                    tekst('linkOrcid')
                );
            }
            // Adres PBN składa backend (zna pbn_api_root uczelni z requestu) —
            // sklejanie go tutaj z literału prowadziło w instalacji multi-hosted
            // do cudzego, publicznego PBN.
            if (/^https?:\/\//.test(info.pbn_url || '')) {
                link(info.pbn_url, tekst('linkPbn'));
            }
        }

        // FD#512: ostrzeżenie, gdy wybrany autor ma inny PBN UID niż osoba
        // w danych pracy. Serwer sprawdza to samo przy zapisie.
        function pokazInnyPbnUid(info) {
            var $box = $('#modal-inny-pbn-uid');
            var $row = $('#author-row-' + $('#modal-author-id').val());
            var uidPracy = $row.attr('data-pbn-uid') || '';
            var uidAutora = (info && info.pbn_uid_id) || '';
            $('#modal-inny-pbn-uid-blad').hide();
            $('#modal-inny-pbn-uid-zgoda').prop('checked', false);
            if (!uidPracy || !uidAutora || uidPracy === uidAutora) {
                $box.hide();
                return;
            }
            function link(id, uid, url) {
                var $a = $(id).text(uid);
                // Tylko adres http(s) — wartość z atrybutu wiersza.
                if (/^https?:\/\//.test(url || '')) {
                    $a[0].setAttribute('href', encodeURI(url));
                } else {
                    $a.removeAttr('href');
                }
            }
            link('#modal-pbn-uid-pracy', uidPracy, $row.attr('data-pbn-url'));
            link('#modal-pbn-uid-autora', uidAutora, info.pbn_url);
            $('#modal-inny-pbn-uid-zgoda').prop(
                'checked', $row.attr('data-inny-pbn-uid-zgoda') === uidAutora
            );
            $box.show();
        }

        // Fetch info dla wybranego autora BPP i odśwież linki.
        function updateAuthorLinks(autorPk) {
            var $links = $('#modal-author-links');
            pokazInnyPbnUid(null);
            if (!autorPk) { $links.empty(); return; }
            var base = $modal.data('author-info-base');
            $.getJSON(base + autorPk + '/info/').done(function(info) {
                // Odpowiedź dla autora, którego redaktor już zmienił — pomiń.
                if (String($('#modal-autor-select').val()) !== String(info.pk)) {
                    return;
                }
                renderAuthorLinks(info);
                pokazInnyPbnUid(info);
            })
                .fail(function() { $links.empty(); });
        }

        // Wstrzykuje sekcję kandydatów (partial z server-side rendering)
        // dla danego ImportedAuthor.pk.
        function loadCandidatesSection(importedAuthorPk) {
            var $sec = $('#modal-candidates-section');
            var base = $modal.data('candidates-modal-base');
            $sec.empty();
            $.get(base + importedAuthorPk + '/candidates-modal/').done(
                function(html) {
                    // xss-ok: partial renderowany przez serwer z autoescape
                    $sec.html(html);
                }
            );
        }

        // Klik na kandydata w modalu → ustaw select2 + odśwież linki +
        // przeładuj dyscypliny (bez submitu — user musi kliknąć Zapisz).
        $(document).off('click.modalCand', '.modal-candidate-button');
        $(document).on(
            'click.modalCand',
            '.modal-candidate-button',
            function() {
                var $btn = $(this);
                var pk = $btn.data('autor-pk');
                var disp = $btn.attr('data-autor-display');
                var jPk = $btn.data('jednostka-pk');
                var jDisp = $btn.attr('data-jednostka-display');

                var $autor = $('#modal-autor-select');
                $autor.empty().append(opcjaWybrana(disp, pk));
                $autor.trigger('change.select2');

                if (jPk) {
                    var $j = $('#modal-jednostka-select');
                    $j.empty().append(opcjaWybrana(jDisp, jPk));
                    $j.trigger('change.select2');
                }

                // Podświetl wybrany wiersz na liście kandydatów
                $('.modal-candidate-row').removeClass(
                    'modal-candidate-selected'
                );
                $btn.closest('.modal-candidate-row').addClass(
                    'modal-candidate-selected'
                );

                updateAuthorLinks(pk);
                // Przeładuj listę dyscyplin dla wybranego autora + roku
                loadModalDyscypliny(pk);
            }
        );

        // Po zmianie autora w select2 — odśwież linki i dyscypliny.
        $(document).off('change.modalLinks', '#modal-autor-select');
        $(document).on(
            'change.modalLinks',
            '#modal-autor-select',
            function() {
                var v = $(this).val();
                updateAuthorLinks(v);
                loadModalDyscypliny(v);
            }
        );

        function loadModalDyscypliny(autorId) {
            var $d = $('#modal-dyscyplina-select');
            var $info = $('#modal-dyscyplina-brak-przypisania');
            var cur = $d.val();
            $d.empty().append('<option value="">---</option>');
            $info.hide().empty();
            if (!(autorId && rok)) return;
            // FD#620: ID autora i rok zawsze jako napisy — jQuery .data()
            // zamienia data-autor-pk na Number, a autocomplete przyjmował tylko
            // napis (pusta lista dyscyplin). ``typowe`` — gdy autor nie ma
            // dyscypliny na rok pracy, serwer podpowie dyscypliny autora
            // z wcześniejszego roku albo typowe dla uczelni.
            var fwd = JSON.stringify({
                autor: String(autorId), rok: String(rok), typowe: true,
                miejsce: 'importer'
            });
            $.ajax({
                url: $d.data('url'),
                data: {forward: fwd},
                dataType: 'json'
            }).done(function(data) {
                var withId = [];
                var $target = $d;
                // Handler „ostatnia jednostka i dyscyplina” mógł już dopisać
                // opcję — usuń ją, żeby nie było duplikatu (lista z serwera ma
                // pierwszeństwo, zaznaczenie odtwarza ``cur``).
                if (!cur) { cur = $d.val(); }
                $d.find('option').filter(function() {
                    return this.value !== '';
                }).remove();
                data.results.forEach(function(item) {
                    if (item.children) {
                        $target = $('<optgroup>').attr('label', item.text);
                        $d.append($target);
                        item.children.forEach(function(ch) {
                            withId.push(ch);
                            $target.append(
                                $('<option>').val(ch.id).text(ch.text)
                                    .prop('selected', String(ch.id) === String(cur))
                            );
                        });
                    } else if (item.id) {
                        withId.push(item);
                        $d.append(
                            $('<option>').val(item.id).text(item.text)
                                .prop('selected', String(item.id) === String(cur))
                        );
                    }
                });
                var bp = data.brak_przypisania;
                if (bp) {
                    $info.text(podstaw(
                        tekst('brakPrzypisania'),
                        {rok: bp.rok, zrodlo: bp.opis_zrodla}
                    )).show();
                    // Bez auto-wyboru — operator świadomie wybiera dyscyplinę,
                    // którą przypiszemy autorowi.
                    $d.trigger('change.select2');
                    return;
                }
                // Brak dyscyplin do wyboru (np. autor bez przypisania na rok
                // pracy, a uczelnia wyłączyła dopisywanie dyscyplin) — serwer
                // zwraca sam komunikat bez ID; pokaż go zamiast pustej listy.
                if (!withId.length) {
                    var komunikaty = data.results.filter(function(item) {
                        return !item.id && !item.children && item.text;
                    });
                    if (komunikaty.length) {
                        $info.text(podstaw(
                            tekst('brakDyscyplin'),
                            {komunikat: komunikaty[0].text}
                        )).show();
                    }
                }
                // Auto-select gdy dla autora+roku istnieje DOKLADNIE jedna
                // dyscyplina i user jeszcze nic nie wybrał — odzwierciedla
                // server-side ostatnia_dyscyplina() z bpp.views.api.
                if (withId.length === 1 && !cur) {
                    $d.val(String(withId[0].id));
                }
                $d.trigger('change.select2');
            });
        }

        // Open modal: row click or Edytuj button
        function openAuthorModal($row) {
            initModalSelect2();

            $('#modal-author-title').text(podstaw(
                tekst('tytulEdycji'),
                {nazwa: $row.attr('data-author-name')}
            ));
            $('#modal-author-id').val(
                $row.data('author-id')
            );
            // Bez atrybutów hx-*: formularz wysyła handler „submit” niżej.
            // Z hx-post szły dwa żądania naraz, a to od htmx omijało pytanie
            // o zgodę na osobę z innym PBN UID.
            $('#modal-author-form')
                .attr('data-post-url', $row.data('match-url'))
                .attr(
                    'data-target',
                    '#author-row-' + $row.data('author-id')
                );

            // Set autor
            var $autor = $('#modal-autor-select');
            $autor.empty();
            if ($row.data('autor-pk')) {
                $autor.append(opcjaWybrana(
                    $row.attr('data-autor-name'), $row.data('autor-pk')
                ));
            }
            $autor.trigger('change.select2');

            // Set jednostka
            var $j = $('#modal-jednostka-select');
            $j.empty();
            if ($row.data('jednostka-pk')) {
                $j.append(opcjaWybrana(
                    $row.attr('data-jednostka-name'), $row.data('jednostka-pk')
                ));
            }
            $j.trigger('change.select2');

            // Pre-fill "Zapisany jako"
            $('#modal-zapisany-jako').val(
                $row.data('zapisany-jako') || ''
            );

            // Pre-fill typ autora (autor/redaktor)
            $('#modal-typ-select').val(String($row.data('typ') || '0'));

            // Pre-fill dyscyplina (jeśli była) — full lista załaduje się
            // przez loadModalDyscypliny() niżej.
            var $d = $('#modal-dyscyplina-select');
            $d.empty().append('<option value="">---</option>');
            if ($row.data('dyscyplina-pk')) {
                $d.append(opcjaWybrana(
                    $row.attr('data-dyscyplina-name'), $row.data('dyscyplina-pk')
                ));
            }
            $d.trigger('change.select2');

            // Załaduj sekcję kandydatów (server-side partial)
            loadCandidatesSection($row.data('author-id'));

            // Linki dla obecnie wybranego autora
            updateAuthorLinks($row.data('autor-pk'));

            // Pełna lista dyscyplin dla wybranego autora + roku
            loadModalDyscypliny($row.data('autor-pk'));

            $modal.foundation('open');
        }

        // Klik gdziekolwiek na wierszu otwiera modal. Inline formy
        // (hx-post na "Ustaw ORCID") oraz przycisk "Edytuj" wewnątrz
        // wiersza zatrzymują propagację, żeby ich kliknięcie nie
        // otwierało dodatkowo modala.
        $(document).off(
            'click.authorModal',
            '.author-row-clickable'
        );
        $(document).on(
            'click.authorModal',
            '.author-row-clickable',
            function() {
                openAuthorModal($(this));
            }
        );

        $(document).off(
            'click.authorModal',
            '.author-row-clickable .btn-edit-author'
        );
        $(document).on(
            'click.authorModal',
            '.author-row-clickable .btn-edit-author',
            function(e) {
                e.stopPropagation();
                openAuthorModal(
                    $(this).closest(
                        '.author-row-clickable'
                    )
                );
            }
        );

        // "Utwórz nowego autora" w modalu — POST do per-wierszowego
        // endpointu create-new, swap wiersza, zamknij modal. Reużywa ten
        // sam mechanizm co zbiorczy żółty przycisk (Freshdesk #383).
        $('#modal-create-new-author').on('click', function() {
            var importedId = $('#modal-author-id').val();
            if (!importedId) return;
            var base = $modal.data('create-new-base');
            var url = base + importedId + '/create-new/';
            htmx.ajax('POST', url, {
                target: '#author-row-' + importedId,
                swap: 'outerHTML',
                values: {
                    csrfmiddlewaretoken: $modal.find(
                        '[name=csrfmiddlewaretoken]'
                    ).val(),
                    zapisany_jako: $('#modal-zapisany-jako').val() || ''
                }
            });
            $modal.foundation('close');
        });

        // Submit modal form via HTMX and close
        $('#modal-author-form').on('submit', function(e) {
            e.preventDefault();
            var $form = $(this);
            var innyPbnUid = $('#modal-inny-pbn-uid-zgoda').is(':checked');
            if ($('#modal-inny-pbn-uid').is(':visible') && !innyPbnUid) {
                $('#modal-inny-pbn-uid-blad').show();
                return;
            }
            htmx.ajax(
                'POST',
                $form.attr('data-post-url'),
                {
                    target: $form.attr('data-target'),
                    swap: 'outerHTML',
                    values: {
                        csrfmiddlewaretoken: $form.find(
                            '[name=csrfmiddlewaretoken]'
                        ).val(),
                        autor: $(
                            '#modal-autor-select'
                        ).val() || '',
                        jednostka: $(
                            '#modal-jednostka-select'
                        ).val() || '',
                        dyscyplina: $(
                            '#modal-dyscyplina-select'
                        ).val() || '',
                        zapisany_jako: $(
                            '#modal-zapisany-jako'
                        ).val() || '',
                        typ: $('#modal-typ-select').val() || '0',
                        inny_pbn_uid: innyPbnUid ? '1' : ''
                    }
                }
            );
            $modal.foundation('close');
        });
    });
})();
