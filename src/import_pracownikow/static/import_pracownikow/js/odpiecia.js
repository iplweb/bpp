// Odpięcia importu pracowników: DataTables tabeli odpięć, resync wiersza
// po htmx-swapie i akcje zbiorcze dla bieżącego filtra. Przeniesione ze
// skryptu inline odpiecia.html (CSP bez 'unsafe-inline').
$(function () {
    var tabela = document.getElementById('tabela-odpiec');
    if (!tabela) { return; }
    var dt = $(tabela).DataTable({
        paging: false,  // wszystkie wiersze w DOM → htmx-targety (#odpiecie-X) żyją
        info: false,
        order: [],  // zachowaj kolejność serwera
        // kolumna „Odepnij?” (index 2) — bez sortowania/filtrowania;
        // po pełnej integracji tej kolumny nie ma, więc bez targetu
        // (atrybut data-kolumna-akcji tylko w fazie edytowalnej)
        columnDefs: tabela.hasAttribute('data-kolumna-akcji')
            ? [{orderable: false, searchable: false, targets: [2]}]
            : []
    });
    // Resync po htmx-swapie wiersza: swap jest innerHTML (patrz
    // _odpiecie_row.html), więc węzeł <tr> ZOSTAJE — ten sam, który zna
    // DataTables, dlatego dt.row(tr).invalidate('dom') przeczytuje jego
    // świeże komórki. (Przy outerHTML nowy <tr> był nieznany → resync
    // bezczynny, search/redraw przywracał starą treść — uwaga #6.)
    document.body.addEventListener('htmx:afterSettle', function (e) {
        var tr = e.detail && e.detail.elt ? e.detail.elt.closest('tr') : null;
        if (tr && $.fn.dataTable.isDataTable('#tabela-odpiec')
               && $('#tabela-odpiec')[0].contains(tr)) {
            try {
                dt.row(tr).invalidate('dom');
            } catch (err) {
                // Wiersz spoza tabeli — nie ma czego odświeżać.
                console.warn('[odpięcia] resync wiersza pominięty:', err);
            }
        }
    });

    // Akcja zbiorcza (poz. 1): zbierz pk wierszy z BIEŻĄCEGO filtra
    // DataTables (search zastosowany), wstrzyknij jako ukryte pola i
    // wyślij formularz. Przyciski istnieją tylko w fazie edytowalnej.
    var btnZaznacz = document.getElementById('btn-zaznacz-filtr');
    var btnOdznacz = document.getElementById('btn-odznacz-filtr');
    if (btnZaznacz && btnOdznacz) {
        var wyslij = function (zaznacz) {
            var pks = [];
            dt.rows({ search: 'applied' }).every(function () {
                var id = this.node() && this.node().id;
                var m = id && id.match(/^odpiecie-(\d+)$/);
                if (m) { pks.push(m[1]); }
            });
            if (!pks.length) { return; }
            if (zaznacz === '1' && !window.confirm(
                'Zaznaczyć ' + pks.length + ' powiązań do odpięcia? '
                + 'Odpięcie (zakończenie zatrudnienia) wykona się dopiero '
                + 'przy zapisie do bazy.')) { return; }
            var cont = document.getElementById('zaznacz-hidden-pks');
            cont.innerHTML = '';
            pks.forEach(function (pk) {
                var i = document.createElement('input');
                i.type = 'hidden'; i.name = 'odp_pk'; i.value = pk;
                cont.appendChild(i);
            });
            document.getElementById('zaznacz-flaga').value = zaznacz;
            document.getElementById('form-zaznacz-odpiecia').submit();
        };
        btnZaznacz.addEventListener('click', function () { wyslij('1'); });
        btnOdznacz.addEventListener('click', function () { wyslij('0'); });
    }
});
