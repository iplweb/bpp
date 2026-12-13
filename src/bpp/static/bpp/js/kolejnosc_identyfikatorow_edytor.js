/* FD#708: edytor kolejności identyfikatorów na stronie autora (admin
 * uczelni).
 *
 * jquery-ui .sortable na liście kafelków; stan (kolejność + widoczność)
 * zapisywany do ukrytego inputa przy każdej zmianie jako
 *   [{"pk": 3, "widoczny": true}, ...]
 * „Przywróć ustawienie ze słownika” układa kafelki jak w słowniku i zaznacza
 * wszystkie — po zapisaniu formularza uczelnia znów idzie za słownikiem.
 */
(function () {
    "use strict";

    var $ = (window.django && window.django.jQuery) || window.jQuery;
    if (!$) {
        return;
    }

    function serializuj($edytor) {
        var dane = [];
        $edytor.find(".kolejnosc-identyfikatorow-kafelek").each(function () {
            var $kafelek = $(this);
            dane.push({
                pk: parseInt($kafelek.data("pk"), 10),
                widoczny: !!$kafelek.find(".kolejnosc-identyfikatorow-widoczny").prop("checked")
            });
        });
        $edytor.find(".kolejnosc-identyfikatorow-wartosc").val(JSON.stringify(dane));
    }

    function przywroc($edytor) {
        var $lista = $edytor.find(".kolejnosc-identyfikatorow-lista");
        var kolejnosc = $edytor.data("kolejnosc-slownika") || [];
        $.each(kolejnosc, function (_, pk) {
            $lista.append($lista.find('[data-pk="' + pk + '"]'));
        });
        $lista.find(".kolejnosc-identyfikatorow-widoczny").prop("checked", true);
        serializuj($edytor);
    }

    function inicjuj($edytor) {
        if ($.fn.sortable) {
            $edytor.find(".kolejnosc-identyfikatorow-lista").sortable({
                handle: ".kolejnosc-uchwyt",
                update: function () {
                    serializuj($edytor);
                }
            });
        }
        $edytor.on("click", ".kolejnosc-identyfikatorow-przywroc", function (e) {
            e.preventDefault();
            przywroc($edytor);
        });
        $edytor.on("change", ".kolejnosc-identyfikatorow-widoczny", function () {
            serializuj($edytor);
        });
        serializuj($edytor);
    }

    $(function () {
        $(".kolejnosc-identyfikatorow-edytor").each(function () {
            inicjuj($(this));
        });
    });
})();
