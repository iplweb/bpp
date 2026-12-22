/**
 * FD#742: podpowiedź przy „Nr zeszytu” = „0” (tryb ciągły w Crossrefie).
 *
 * Formularze w panelu /admin/; dołączane przez admin/nr_zeszytu_tryb_ciagly_podpowiedz.html.
 * Dawniej skrypt inline (ostra CSP, docs/deweloper/csp.md).
 */
(function ($) {
    $(document).ready(function () {
        var pole = $("#id_nr_zeszytu");
        if (!pole.length) {
            return;
        }
        var podpowiedz = $("<div class='help bpp-nr-zeszytu-tryb-ciagly'></div>");
        podpowiedz.text(
            "ℹ️ Numer „0” oznacza zwykle, że czasopismo wydaje artykuły " +
            "w trybie ciągłym, bez zeszytów. BPP nie wyśle go do PBN " +
            "i nie pokaże w opisie bibliograficznym. Możesz zostawić pole puste."
        );
        podpowiedz.insertAfter(pole);

        function odswiez() {
            podpowiedz.toggle(/^\s*0+\s*$/.test(pole.val()));
        }

        pole.on("input change", odswiez);
        odswiez();
    });
}(django.jQuery));
