/* FD#707: edytor kolejności linków zewnętrznych (admin uczelni).
 *
 * jquery-ui .sortable na liście kafelków; stan (kolejność + widoczność)
 * zapisywany do ukrytego inputa przy każdej zmianie jako
 *   [{"klucz": str, "widoczny": bool}, ...]
 */
(function () {
    "use strict";

    var $ = (window.django && window.django.jQuery) || window.jQuery;
    if (!$) {
        return;
    }

    function serializuj($edytor) {
        var dane = [];
        $edytor.find(".kolejnosc-linkow-kafelek").each(function () {
            var $kafelek = $(this);
            dane.push({
                klucz: String($kafelek.data("klucz")),
                widoczny: !!$kafelek.find(".kolejnosc-widoczny").prop("checked")
            });
        });
        $edytor.find(".kolejnosc-linkow-wartosc").val(JSON.stringify(dane));
    }

    function inicjuj($edytor) {
        if ($.fn.sortable) {
            $edytor.find(".kolejnosc-linkow-lista").sortable({
                handle: ".kolejnosc-uchwyt",
                update: function () {
                    serializuj($edytor);
                }
            });
        }
        $edytor.on("change", ".kolejnosc-widoczny", function () {
            serializuj($edytor);
        });
        serializuj($edytor);
    }

    $(function () {
        $(".kolejnosc-linkow-edytor").each(function () {
            inicjuj($(this));
        });
    });
})();
