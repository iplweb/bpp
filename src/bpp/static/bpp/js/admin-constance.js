/**
 * Konfiguracja django-constance w panelu /admin/
 * (admin/constance/change_list.html): zwijane sekcje, kalendarz, porządki
 * w polach URL, przycisk „przywróć domyślną”.
 *
 * Dawniej skrypt inline (ostra CSP, docs/deweloper/csp.md).
 */
(function($) {
    $(document).ready(function() {
        // Initialize collapsible fieldsets
        $("#grp-content-container .grp-collapse").grp_collapsible();

        // Initialize date/time pickers
        grappelli.initDateAndTimePicker();

        // HACK: get rid of currently/change with URL-fields
        $('p.url').each(function () {
            $(this).find("a").remove();
            // Zostaje samo pole: etykiety „Obecnie:”/„Zmień:” i <br> znikają
            // jako węzły (bez ponownego parsowania HTML-a z wartością pola).
            $(this).contents().filter(function () {
                return this.nodeType === Node.TEXT_NODE || this.nodeName === "BR";
            }).remove();
        });

        // Reset to default functionality
        $('#grp-changelist.grp-editable').on('click', '.reset-link', function(e) {
            e.preventDefault();

            var field = $('#' + this.dataset.fieldId);
            var fieldType = this.dataset.fieldType;

            if (fieldType === 'checkbox') {
                field.prop('checked', this.dataset.default === 'true');
            } else if (fieldType === 'date') {
                var defaultDate = new Date(this.dataset.default * 1000);
                $('#' + this.dataset.fieldId).val(
                    defaultDate.strftime(get_format('DATE_INPUT_FORMATS')[0])
                );
            } else if (fieldType === 'datetime') {
                var defaultDate = new Date(this.dataset.default * 1000);
                $('#' + this.dataset.fieldId + '_0').val(
                    defaultDate.strftime(get_format('DATE_INPUT_FORMATS')[0])
                );
                $('#' + this.dataset.fieldId + '_1').val(
                    defaultDate.strftime(get_format('TIME_INPUT_FORMATS')[0])
                );
            } else {
                field.val(this.dataset.default);
            }
        });
    });
})(grp.jQuery);
