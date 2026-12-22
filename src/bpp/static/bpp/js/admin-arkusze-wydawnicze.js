/**
 * Przeliczanie znaków wydawniczych na arkusze (÷ 40 000) i z powrotem.
 *
 * Formularze w panelu /admin/; dołączane przez admin/liczba_arkuszy_wydawniczych.html.
 * Dawniej skrypt inline (ostra CSP, docs/deweloper/csp.md).
 */
(function ($) {

    $(document).ready(function () {

        // xss-ok: stały znacznik z kodu, bez danych
        $("<span> ÷ 40,000 = <input type='text' " +
            "id='id_liczba_arkuszy_wydawniczych' style='width:150px;'>" +
            " arkuszy</span>").insertAfter($
        ("#id_liczba_znakow_wydawniczych"));

        $("#id_liczba_arkuszy_wydawniczych").on("change", function (v) {
            var arkusze = $("#id_liczba_arkuszy_wydawniczych").val();

            if (arkusze != '')
                $("#id_liczba_znakow_wydawniczych").val(
                    arkusze * 40000.0);

        });

        $("#id_liczba_znakow_wydawniczych").on("change", function (v) {
            var znaki = $("#id_liczba_znakow_wydawniczych").val();

            if (znaki != '')
                $("#id_liczba_arkuszy_wydawniczych").val(
                    Number(znaki / 40000.0).toFixed(2));
        });

        $("#id_liczba_znakow_wydawniczych").trigger("change");
    });
}(django.jQuery));
