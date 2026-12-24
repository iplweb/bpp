// Drobne skrypty kroków kreatora („Klasyfikacja”, „Źródło”, „Przegląd”),
// przeniesione ze skryptów inline fragmentów HTMX (CSP bez
// 'unsafe-inline'). Uruchamia je importerNaFragmencie (kreator.js).
(function() {
    // ===== Klasyfikacja =====
    // Pokazuj grupę pól zależnie od wybranego rodzaju rekordu. Odpala się
    // NA ZMIANIE radia ORAZ NA ZAŁADOWANIU kroku (po błędzie walidacji
    // bound form z radiem PATENT musi od razu pokazać grupę patentową).
    importerNaFragmencie(
        '[data-importer-krok="klasyfikacja"]', 'klasyfikacja',
        function(krok) {
            function stosujRodzaj() {
                var zazn = krok.querySelector(
                    'input[name="rodzaj_rekordu"]:checked'
                );
                var patent = zazn && zazn.value === 'patent';
                var std = krok.querySelector('#verify-standard-fields');
                var pat = krok.querySelector('#verify-patent-fields');
                if (std) { std.style.display = patent ? 'none' : ''; }
                if (pat) { pat.style.display = patent ? '' : 'none'; }
            }
            var radia = krok.querySelectorAll('input[name="rodzaj_rekordu"]');
            for (var i = 0; i < radia.length; i++) {
                radia[i].addEventListener('change', stosujRodzaj);
            }
            stosujRodzaj();
        }
    );

    // ===== Źródło (rozdział): wydawnictwo nadrzędne BPP / PBN =====
    importerNaFragmencie(
        'select.importer-zrodlo-select2', 'zrodloSelect2',
        function(el) {
            var $el = $(el);
            $el.select2({
                ajax: {
                    url: $el.data('url'),
                    dataType: 'json',
                    delay: 300,
                    data: function(params) {
                        // Numer strony: bez niego przewijanie dociągało
                        // w kółko stronę 1.
                        return {q: params.term, page: params.page};
                    },
                    processResults: function(data) {
                        return data;
                    }
                },
                minimumInputLength: 2,
                placeholder: $el.attr('data-placeholder'),
                allowClear: true,
                language: $el.attr('data-jezyk')
            });
        }
    );

    // ===== Przegląd: tabela autorów do przypisania =====
    importerNaFragmencie(
        '#review-authors-table', 'tabelaPrzeglad',
        function(tabela) {
            importerTabelaAutorow(tabela, 1, [3, 4, 5]);
        }
    );
})();
