// Tabela autorów w krokach „Autorzy” i „Przegląd”: DataTables z wierszem
// filtrów pod nagłówkiem (pole tekstowe dla wybranych kolumn, listy
// wartości dla pozostałych). Przeniesione ze skryptów inline obu kroków
// (CSP bez 'unsafe-inline'). Teksty i język z atrybutów data-* tabeli:
//   data-tekst-imie-nazwisko — podpowiedź pola tekstowego,
//   data-tekst-wszystkie     — pierwsza pozycja list wartości,
//   data-dt-jezyk-url        — plik tłumaczeń DataTables (brak = angielski).
function importerTabelaAutorow(tabela, textColIdx, selectCols) {
    var table = $(tabela);
    if (!table.length || !$.fn.DataTable
        || $.fn.DataTable.isDataTable(table)) {
        return;
    }
    // Do 10 wierszy wszystko mieści się na jednej stronie: bez
    // stronicowania, wyboru „Pokaż N pozycji” i licznika.
    var wieleWierszy = table.find('tbody tr').length > 10;
    var opcje = {
        paging: wieleWierszy,
        lengthChange: wieleWierszy,
        pageLength: 10,
        ordering: false,
        info: wieleWierszy,
        searching: true,
        initComplete: function() {
            var api = this.api();
            var textCols = [
                {idx: textColIdx, ph: table.attr('data-tekst-imie-nazwisko')}
            ];

            var $header = table.find('thead');
            var $row = $(
                '<tr class="dt-column-filters"></tr>'
            );
            var selects = {};

            api.columns().every(function(idx) {
                var tc = textCols.find(function(c) {
                    return c.idx === idx;
                });
                if (tc) {
                    var $td = $('<th></th>');
                    var $input = $('<input type="text">')
                        .attr('placeholder', tc.ph)
                        .attr('style', 'width:100%;'
                            + 'font-size:0.8rem;'
                            + 'padding:0.2rem 0.4rem');
                    $input.on(
                        'keyup change',
                        function() {
                            api.column(idx)
                                .search(this.value)
                                .draw();
                        }
                    );
                    $td.append($input);
                    $row.append($td);
                } else if (
                    selectCols.indexOf(idx) !== -1
                ) {
                    var $td2 = $('<th></th>');
                    var $sel = $('<select>')
                        .attr('data-col', idx)
                        .attr('style', 'width:100%;'
                            + 'font-size:0.8rem;'
                            + 'padding:0.2rem 0.4rem;'
                            + 'height:auto')
                        .append($('<option value="">').text(
                            table.attr('data-tekst-wszystkie')
                        ));
                    $sel.on('change', function() {
                        var ci = $(this).data('col');
                        var val = $.fn.dataTable
                            .util.escapeRegex(
                                $(this).val()
                            );
                        api.column(ci).search(
                            val ? '^' + val + '$'
                                : '',
                            true, false
                        ).draw();
                    });
                    selects[idx] = $sel;
                    $td2.append($sel);
                    $row.append($td2);
                } else {
                    $row.append('<th></th>');
                }
            });
            $header.append($row);

            // Komórka przychodzi jako HTML wyrenderowany przez serwer (nazwy
            // są w nim escapowane). DOMParser służy tu tylko do odczytania
            // tekstu z tego HTML-u (odkodowania encji); nie jest
            // zabezpieczeniem. Bezpieczeństwo zapewnia to, że wynik
            // trafia na stronę wyłącznie jako tekst (new Option, .text()),
            // nigdy przez .html() ani innerHTML.
            function tekstKomorki(d) {
                return (new DOMParser().parseFromString(
                    String(d == null ? '' : d), 'text/html'
                ).body.textContent || '').trim();
            }

            function rebuildSelects() {
                selectCols.forEach(function(idx) {
                    var $sel = selects[idx];
                    var cur = $sel.val();
                    var prev = api.column(idx)
                        .search();
                    api.column(idx).search('');
                    var vals = {};
                    api.column(idx, {
                        search: 'applied'
                    }).data().each(function(d) {
                        // Tylko tekst komórki, poza dokumentem strony (w
                        // przeciwieństwie do $('<div/>').html(d) nic tu nie
                        // trafia do DOM strony).
                        var txt = tekstKomorki(d);
                        if (txt) vals[txt] = true;
                    });
                    api.column(idx).search(
                        prev, true, false
                    );
                    $sel.find(
                        'option:not(:first)'
                    ).remove();
                    Object.keys(vals).sort()
                        .forEach(function(v) {
                            $sel.append(new Option(v, v));
                        });
                    if (cur && $sel.find('option').filter(
                        function() { return this.value === cur; }
                    ).length) {
                        $sel.val(cur);
                    }
                });
            }
            rebuildSelects();
            api.on('draw', rebuildSelects);
        }
    };
    // FD 745: w wersji angielskiej bez pliku języka — DataTables mówi
    // po angielsku.
    var jezykUrl = table.attr('data-dt-jezyk-url');
    if (jezykUrl) {
        opcje.language = {url: jezykUrl};
    }
    table.DataTable(opcje);
}
