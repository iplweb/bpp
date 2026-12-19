// Lista sesji importu (partials/session_list.html): filtry z select2,
// sortowanie DataTables wysyłane do serwera, kanoniczny adres w pasku.
// Przeniesione ze skryptu inline fragmentu HTMX (CSP bez 'unsafe-inline');
// dane z atrybutów data-* #session-list-container.
// Inicjalizacja idempotentna. Przy nawigacji htmx + Wstecz (szczególnie
// bfcache / history-restore w Safari) ten fragment potrafi się wykonać
// ponownie na DOM-ie, gdzie DataTable/select2 są JUŻ zainicjalizowane.
// Bez zabezpieczeń DataTable rzucał „Cannot reinitialise DataTable", co
// przerywało przetwarzanie htmx nowej treści → uchwyty hx-* nie były
// podpinane → strona stawała się nieklikalna. Guardy poniżej sprawiają,
// że powtórne wywołanie jest no-opem zamiast wyjątku.
(function() {
    function initSessionList(kontener) {
        try {
            var jezyk = kontener.getAttribute('data-jezyk');
            var $form = $(kontener).find('#session-filter-form');
            if (!$form.length) {
                return;
            }

            // Natywne „change” z nazwanych pól → „filtry”. Formularz jest
            // podmieniany razem z listą, więc nasłuch podpinamy raz na
            // każdy nowy element formularza.
            var formularz = $form[0];
            if (!formularz.bppNasluchZmian) {
                formularz.bppNasluchZmian = true;
                formularz.addEventListener('change', function(e) {
                    if (e.target.name) {
                        htmx.trigger(formularz, 'filtry');
                    }
                });
            }

            // FD#615: pełna strona mogła powstać z zapamiętanego widoku
            // (wejście bez parametrów) albo z ?wyczysc=1 — pokaż w pasku
            // adresu kanoniczny URL widoku, żeby odświeżenie i zakładka
            // dawały to samo. Przy żądaniach HTMX robi to nagłówek serwera.
            var kanoniczny = kontener.getAttribute('data-kanoniczny-url');
            if (kanoniczny !== null
                    && window.location.pathname + window.location.search
                    !== kanoniczny) {
                window.history.replaceState(
                    window.history.state, '', kanoniczny
                );
            }

            // select2 tylko na jeszcze-nie-zainicjalizowanych polach
            // (.select2-hidden-accessible znaczy „już podpięte").
            // select2 wyzwala „change” jQuery, którego natywny nasłuch
            // htmx nie widzi — stąd jawne htmx.trigger.
            $('#session-list-container .importer-user-select2')
                .not('.select2-hidden-accessible')
                .select2({
                    placeholder: kontener.getAttribute('data-placeholder-uzytkownik'),
                    allowClear: true,
                    language: jezyk,
                    width: '150px'
                })
                .on('change', function() {
                    htmx.trigger($form[0], 'filtry');
                });

            $('#session-list-container .importer-multi-select2')
                .not('.select2-hidden-accessible')
                .each(function() {
                    $(this).select2({
                        placeholder: $(this).data('placeholder'),
                        allowClear: true,
                        closeOnSelect: false,
                        language: jezyk,
                        width: '100%'
                    });
                    $(this).data('wartoscPrzyOtwarciu',
                                 JSON.stringify($(this).val() || []));
                })
                // Wiele statusów wybiera się przy otwartej liście; żądanie
                // (i podmiana listy) dopiero po jej zamknięciu, gdy wybór
                // się zmienił — inaczej każde kliknięcie zamykałoby listę.
                .on('select2:open', function() {
                    $(this).data('wartoscPrzyOtwarciu',
                                 JSON.stringify($(this).val() || []));
                })
                .on('select2:close', function() {
                    var $sel = $(this);
                    if (JSON.stringify($sel.val() || [])
                            !== $sel.data('wartoscPrzyOtwarciu')) {
                        htmx.trigger($form[0], 'filtry');
                    }
                })
                // Usunięcie wyboru „x” bez otwierania listy.
                .on('select2:unselect select2:clear', function() {
                    var $sel = $(this);
                    setTimeout(function() {
                        if (!$sel.data('select2')
                                || !$sel.data('select2').isOpen()) {
                            $sel.trigger('select2:close');
                        }
                    }, 0);
                });

            // Szybki przełącznik „Tylko błędy importu” (FD#615): ustawia
            // filtr statusu na sam „Błąd importu” albo go czyści.
            $('#session-filter-tylko-bledy')
                .off('click.importerTylkoBledy')
                .on('click.importerTylkoBledy', function() {
                    var $btn = $(this);
                    var wlaczony = $btn.attr('aria-pressed') === 'true';
                    $form.find('select[name="status"]')
                        .val(wlaczony ? [] : [$btn.data('status')])
                        .trigger('change.select2');
                    htmx.trigger($form[0], 'filtry');
                });

            // .off przed .on — żeby powtórny init nie dublował handlera.
            $('#session-filter-reset')
                .off('click.importerReset')
                .on('click.importerReset', function() {
                    $form.find('input[type="text"]').val('');
                    $form.find('input[type="date"]').val('');
                    $form.find('select').each(function() {
                        var $sel = $(this);
                        if ($sel.hasClass('select2-hidden-accessible')) {
                            $sel.val(null)
                                .trigger('change.select2');
                        } else {
                            $sel.val('');
                        }
                    });
                    htmx.trigger($form[0], 'filtry');
                });

            var table = $('#sessions-table');
            if (table.length && $.fn.DataTable
                    && !$.fn.dataTable.isDataTable(table[0])) {
                // Zmiana sortowania klikiem w nagłówek → do pola „sort”
                // i do serwera (URL + zapamiętany widok). Porównanie z
                // bieżącą wartością chroni przed pętlą po ponownym renderze.
                var dt;
                var wyslijSortowanie = function() {
                    var order = dt.order();
                    if (!order.length) {
                        return;
                    }
                    var klucz = $(dt.column(order[0][0]).header())
                        .data('sort-key');
                    if (!klucz) {
                        return;
                    }
                    var wartosc = (order[0][1] === 'desc' ? '-' : '') + klucz;
                    var $sort = $form.find('input[name="sort"]');
                    if ($sort.val() === wartosc) {
                        return;
                    }
                    $sort.val(wartosc);
                    htmx.trigger($form[0], 'filtry');
                };
                // Kolumna startowego sortowania z parametru „sort” (FD#615).
                var sortKolumna = table.find('thead th').index(
                    table.find('thead th').filter(function() {
                        return this.getAttribute('data-sort-key')
                            === kontener.getAttribute('data-sort-key');
                    })
                );
                if (sortKolumna < 0) {
                    sortKolumna = 0;
                }
                var opcje = {
                    paging: true,
                    pageLength: 25,
                    ordering: true,
                    order: [[
                        sortKolumna, kontener.getAttribute('data-sort-kierunek')
                    ]],
                    info: true,
                    searching: false,
                    columnDefs: [
                        {orderable: false, targets: [5, 8]}
                    ],
                    // Nasłuch sortowania dopiero po inicjalizacji (ładowanie
                    // tłumaczeń jest asynchroniczne) — startowe sortowanie
                    // nie może wysyłać żądania.
                    initComplete: function() {
                        table.on('order.dt', wyslijSortowanie);
                        // FD#635: tabela, która nie mieści się w oknie,
                        // przewija się w poziomie we własnym kontenerze —
                        // strona nie dostaje poziomego paska, a skrajne
                        // kolumny („Zmodyfikował”, „Kontynuuj”) da się
                        // przewinąć. Dopiero tutaj: DataTables buduje swój
                        // układ po wczytaniu tłumaczeń (language.url), więc
                        // wcześniejsze owinięcie by rozebrał. Wybór liczby
                        // pozycji i stronicowanie zostają poza kontenerem.
                        if (!table.parent().hasClass('table-scroll')) {
                            table.wrap('<div class="table-scroll"></div>');
                        }
                    }
                };
                var jezykUrl = kontener.getAttribute('data-dt-jezyk-url');
                if (jezykUrl) {
                    opcje.language = {url: jezykUrl};
                }
                dt = table.DataTable(opcje);
            }
        } catch (e) {
            // Nie połykamy po cichu — logujemy. Jeden błąd inicjalizacji
            // (np. wyścig re-init przy Wstecz w Safari) nie może zabić
            // reszty strony.
            console.error(
                '[importer] inicjalizacja listy sesji nie powiodła się:',
                e
            );
        }
    }

    importerNaFragmencie(
        '#session-list-container', 'listaSesji', initSessionList
    );
})();
