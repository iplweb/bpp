/* FD#708: edytor kolejności identyfikatorów na stronie autora (admin
 * uczelni).
 *
 * jquery-ui .sortable na liście kafelków; kolejność zapisywana do ukrytego
 * inputa przy każdej zmianie jako lista pk typów: [3, 1, 2, ...].
 * „Przywróć kolejność ze słownika” układa kafelki jak w słowniku — po
 * zapisaniu formularza uczelnia znów korzysta z kolejności słownika.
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
            dane.push(parseInt($(this).data("pk"), 10));
        });
        $edytor.find(".kolejnosc-identyfikatorow-wartosc").val(JSON.stringify(dane));
    }

    function przywroc($edytor) {
        var $lista = $edytor.find(".kolejnosc-identyfikatorow-lista");
        var kolejnosc = $edytor.data("kolejnosc-slownika") || [];
        $.each(kolejnosc, function (_, pk) {
            $lista.append($lista.find('[data-pk="' + pk + '"]'));
        });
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
        $edytor.on("click", ".kolejnosc-identyfikatorow-przywroc", function () {
            przywroc($edytor);
        });
        serializuj($edytor);
    }

    $(function () {
        $(".kolejnosc-identyfikatorow-edytor").each(function () {
            inicjuj($(this));
        });
    });
})();
