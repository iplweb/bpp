/*
 * Widget wsparcia Freshworks/Freshdesk (freshdesk_widget.html): ustawienia
 * i kolejkujący stub FreshworksWidget, ZANIM support-tab.js (defer) dociągnie
 * właściwy skrypt Freshworks. ID widgetu z atrybutu data-widget-id tego
 * <script>. Język widgetu (fwSettings.locale) z data-locale: Freshworks
 * ustala go raz, przy ładowaniu skryptu, a przełącznik PL/EN i tak
 * przeładowuje stronę.
 */
(function () {
    var skrypt = document.currentScript;
    window.fwSettings = {
        widget_id: Number(skrypt ? skrypt.getAttribute("data-widget-id") : ""),
    };
    var jezyk = skrypt ? skrypt.getAttribute("data-locale") : "";
    if (jezyk) {
        window.fwSettings.locale = jezyk;
    }
    // Stub kolejkuje wywołania w .q; skrypt Freshworks po wyrenderowaniu
    // widgetu odtwarza kolejkę i podmienia window.FreshworksWidget.
    if (typeof window.FreshworksWidget !== "function") {
        var stub = function () {
            stub.q.push(arguments);
        };
        stub.q = [];
        window.FreshworksWidget = stub;
    }
})();
