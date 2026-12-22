/**
 * Filtr „Jednostka nadrzędna” na liście jednostek: wybór w select2 wysyła formularz.
 *
 * Dawniej skrypt inline w admin/filters/jednostka_nadrzedna_filter.html (ostra CSP, docs/deweloper/csp.md).
 */
// Select2 (jQuery) triggeruje 'change' przez jQuery event system -
// addEventListener('change', ...) tego NIE złapie, stąd django.jQuery.
(function ($) {
    $(function () {
        $(document).on("change", "#id_parent", function () {
            document.getElementById("jednostka-nadrzedna-filter-form").submit();
        });
    });
})(django.jQuery);
