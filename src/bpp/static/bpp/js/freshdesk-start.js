/*
 * Widget wsparcia Freshworks/Freshdesk (freshdesk_widget.html): ustawienia
 * i kolejkujący stub FreshworksWidget, ZANIM support-tab.js (defer) dociągnie
 * właściwy skrypt Freshworks. ID widgetu z atrybutu data-widget-id tego
 * <script>.
 */
(function () {
    var skrypt = document.currentScript;
    window.fwSettings = {
        widget_id: Number(skrypt ? skrypt.getAttribute("data-widget-id") : ""),
    };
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
