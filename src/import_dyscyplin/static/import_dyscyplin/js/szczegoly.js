// Szczegóły importu dyscyplin (import_dyscyplin_detail.html): zlecenie
// analizy/przetwarzania pliku, przejście do określania kolumn, tabele
// DataTables wierszy, mignięcie po powiadomieniu, przyciski „integruj”
// i linki filtrów. Przeniesione ze skryptów inline szablonu (CSP bez
// 'unsafe-inline'). Adresy z atrybutów data-* w szablonie, token CSRF
// z atrybutu data-csrf tagu <script>.
(function () {
    var csrf = document.currentScript.getAttribute("data-csrf");

    // Stan „określanie opcji importu”: od razu na stronę kolumn.
    var przekieruj = document.querySelector("[data-import-przekieruj-url]");
    if (przekieruj) {
        // Tylko adres z tej samej domeny (nie np. „javascript:”).
        var cel = new URL(
            przekieruj.getAttribute("data-import-przekieruj-url"),
            location.href
        );
        if (cel.origin === location.origin) {
            location.assign(cel.pathname + cel.search + cel.hash);
        }
    }

    $(document).ready(function () {
        // Stany „nowy” i „opcje importu określone”: okienko + zlecenie pracy.
        var start = document.querySelector("[data-import-start-url]");
        if (start) {
            $("#modal1").foundation('open');
            var zadanie = {
                url: start.getAttribute("data-import-start-url"),
                method: "POST",
                headers: {"X-CSRFToken": csrf},
            };
            if (start.hasAttribute("data-import-start-z-uid")) {
                zadanie.data = {
                    "web_page_uid": channelsBroadcast.messageCookieId
                };
            }
            $.ajax(zadanie);
        }

        var kolumny = {
            do_integracji: [
                {"data": "dopasowanie_autora"},
                {"data": "jednostka"},
                {"data": "wydzial"},
                {"data": "dyscyplina"},
                {"data": "procent_dyscypliny"},
                {"data": "subdyscyplina"},
                {"data": "procent_subdyscypliny"},
            ],
            nie_do_integracji: [
                {"data": "nazwisko"},
                {"data": "imiona"},
                {"data": "jednostka"},
                {"data": "wydzial"},
                {"data": "dyscyplina"},
                {"data": "procent_dyscypliny"},
                {"data": "subdyscyplina"},
                {"data": "procent_subdyscypliny"},
                {"data": "info"}
            ],
            zintegrowane: [
                {"data": "dopasowanie_autora"},
                {"data": "jednostka"},
                {"data": "wydzial"},
                {"data": "dyscyplina"},
                {"data": "procent_dyscypliny"},
                {"data": "subdyscyplina"},
                {"data": "procent_subdyscypliny"},
                {"data": "info"}
            ]
        };
        Object.keys(kolumny).forEach(function (id) {
            var tabela = document.getElementById(id);
            if (!tabela || !tabela.hasAttribute("data-ajax-url")) return;
            $(tabela).DataTable({
                "serverSide": true,
                "ajax": tabela.getAttribute("data-ajax-url"),
                "columns": kolumny[id]
            });
        });

        var original_color = $('div.flash-on-notification').css('background-color');
        $('div.flash-on-notification')
            .animate({'background-color': 'green'}, 300, 'linear')
            .delay(200)
            .animate({'background-color': original_color}, 300, 'easeOutCirc')
            .delay(200)
            .animate({'background-color': 'green'}, 300, 'linear')
            .delay(200)
            .animate({'background-color': original_color}, 300, 'easeOutCirc')
            .delay(200)
            .animate({'background-color': 'green'}, 300, 'linear')
            .delay(200)
            .animate({'background-color': original_color}, 300, 'easeOutCirc')
            .delay(200);
    });

    // Event delegation handlers
    // (data-confirm is handled globally by event-handlers.js)
    document.addEventListener('click', function(e) {
        // Handle integrate action
        var integrateBtn = e.target.closest('[data-integrate-action]');
        if (integrateBtn) {
            e.preventDefault();
            if (integrateBtn.dataset.wToku) return;
            integrateBtn.dataset.wToku = "1";
            var modalId = integrateBtn.dataset.modalId;
            var url = integrateBtn.dataset.integrateUrl;
            if (modalId) {
                $('#' + modalId).foundation('open');
            }
            $.ajax({
                url: url,
                method: 'POST',
                headers: {"X-CSRFToken": csrf},
                data: {'web_page_uid': channelsBroadcast.messageCookieId}
            }).always(function() {
                delete integrateBtn.dataset.wToku;
            });
            return;
        }

        // Handle filter links
        var filterLink = e.target.closest('[data-filter-target]');
        if (filterLink) {
            e.preventDefault();
            var target = filterLink.dataset.filterTarget;
            var value = filterLink.dataset.filterValue || '';
            $('#' + target + '_filter input').val(value).trigger('paste');
            return;
        }
    });
})();
