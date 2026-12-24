/**
 * Przycisk „Uzupełnij” przy polu „Rok” (rok z pola „Informacje”).
 *
 * Formularze w panelu /admin/; dołączane przez admin/uzupelnij_rok_wydawnictwo_ciagle_button_handler.html (dane z data-* elementu <script>).
 * Dawniej skrypt inline (ostra CSP, docs/deweloper/csp.md).
 */
/* Wytnij rok z pola "Informacje" */
(function ($) {
    var dane = document.currentScript.dataset;
    $(document).ready(function () {
        var i = $("#id_rok");

        $("<input id='id_rok_button' type='button' value='Uzupełnij'/>").insertAfter(i);

        var rok_button = $("#id_rok_button");

        rok_button.click(function () {
            var url = dane.url;

            var data = {
                'informacje': $("#id_informacje").val()
            };

            rok_button.val("Czekaj...");
            rok_button.attr('disabled', true);

            $.ajax({
                type: "POST",
                url: url,
                data: data,
                error: function (request, status, error) {
                    alert('Wystąpił błąd (' + status + ', ' + error + ').');

                    rok_button.val("Spróbuj jeszcze raz!");
                    rok_button.attr('disabled', false);

                    return;
                },
                success: function (data, text) {
                    var found = false;

                    rok_button.val("Uzupełniono!");
                    rok_button.attr('disabled', false);

                    if (data.rok) {
                        $("#id_rok").val(data.rok);
                        found = true;
                    }

                    if (!found)
                        rok_button.val("Brak danych");
                }
            });

        });


    });
}(django.jQuery));
