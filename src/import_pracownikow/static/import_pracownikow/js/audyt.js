// Log zmian importu pracowników: DataTables tabeli audytu. Przeniesione
// ze skryptu inline audyt.html (CSP bez 'unsafe-inline').
$(function () {
    // Audyt jest read-only po integracji — pełne DataTables (search +
    // paging), bez per-wierszowego HTMX do zachowania. Kolumna „Zmiany”
    // (index 2) bez sortowania.
    $('#tabela-audyt').DataTable({
        pageLength: 25,
        order: [],
        columnDefs: [{orderable: false, targets: [2]}]
    });
});
