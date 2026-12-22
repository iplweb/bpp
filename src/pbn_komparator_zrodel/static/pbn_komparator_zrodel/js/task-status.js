/*
 * Komparator źródeł BPP-PBN — strona statusu zadania.
 * Zapas: gdy odpytywanie HTMX nie ruszy (u użytkownika strona stała
 * na „Inicjalizacja…”, choć zadanie dawno się skończyło), co 10 s
 * przeładuj całą stronę — gotowe zadanie przekieruje na listę.
 * Przeniesione ze skryptu inline (CSP bez 'unsafe-inline').
 */
(function () {
    var ostatnio = Date.now();
    var kontener = document.getElementById("progress-container");
    kontener.addEventListener("htmx:afterRequest", function () {
        ostatnio = Date.now();
    });
    setInterval(function () {
        if (Date.now() - ostatnio > 12000) {
            window.location.reload();
        }
    }, 10000);
})();
