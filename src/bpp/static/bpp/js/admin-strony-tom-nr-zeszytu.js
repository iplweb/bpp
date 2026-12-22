/**
 * Przycisk „Uzupełnij strony, tom, nr zeszytu” (z pól „Szczegóły”/„Informacje”).
 *
 * Formularze w panelu /admin/; dołączane przez admin/strona_tom_nr_zeszytu_button_handler.html (dane z data-* elementu <script>).
 * Dawniej skrypt inline (ostra CSP, docs/deweloper/csp.md).
 */
(function ($) {
    var dane = document.currentScript.dataset;

    $(document).ready(function () {

        // xss-ok: stały znacznik z kodu, bez danych
        $("<span> <input id='id_strony_get' type='button' value='Uzupełnij " +
            "strony, tom, nr zeszytu'/></span>")
            .insertAfter($("#id_strony"));

        var strony_get_button = $("#id_strony_get");
        var orig = strony_get_button.val();

        strony_get_button.click(function () {
            var s = $("#id_szczegoly").val();
            var i = $("#id_informacje").val();
            if (!s && !i) {
                alert("Aby wykonać zapytanie, potrzebny jest tekst w " +
                    "polu 'Szczegóły' oraz/lub polu 'Informacje'. ")
                return;
            }

            strony_get_button.val("Czekaj...");
            strony_get_button.attr('disabled', true);

            $.ajax({
                type: "POST",
                url: dane.url,
                data: {s: s, i: i},
                error: function (request, status, error) {
                    alert('Wystąpił błąd (' + status + ', ' + error + '). ');

                    strony_get_button.val("Spróbuj jeszcze raz!");
                    strony_get_button.attr('disabled', false);

                    return;
                },
                success: function (data, text) {
                    var found = false;

                    if (data.strony)
                        if (!$("#id_strony").val())
                            $("#id_strony").val(data.strony);

                    if (data.tom)
                        if (!$("#id_tom").val())
                            $("#id_tom").val(data.tom);

                    if (data.nr_zeszytu)
                        if (!$("#id_nr_zeszytu").val())
                            $("#id_nr_zeszytu").val(data.nr_zeszytu);

                    strony_get_button.val("Uzupełniono.");
                    strony_get_button.attr('disabled', false);
                }
            });
        });
    });
}(django.jQuery));
