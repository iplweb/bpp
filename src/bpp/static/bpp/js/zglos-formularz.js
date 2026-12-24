/*
 * Formularz zgłoszenia publikacji (zglos_publikacje/zgloszenie_publikacji_form.html):
 * „dodaj” kolejny formularz z formsetu. Rok domyślny: data-rok przycisku #add-form.
 */
(function ($) {

    $('#add-form').click(function () {
        var index = $('#id_2-TOTAL_FORMS').val()
        var newTable = $('div.form-template').clone()

        newTable.find(':input').each(function () {
            for (attr of ['name', 'id',]) {
                if ($(this).attr(attr) === undefined)
                    continue;

                $(this).attr(
                    attr,
                    $(this).attr(attr).replace('__prefix__', index)
                );
            }
        });

        newTable.find('div').each(function () {
                $(this).attr(
                    "id",
                    $(this).attr("id").replace('__prefix__', index)
                );
            }
        );
        newTable.find('label').each(function () {
                $(this).attr(
                    "for",
                    $(this).attr("for").replace('__prefix__', index)
                );
            }
        );

        newTable.attr("class", "") // remove "form-template"

        newTable.find("#id_2-" + index + "-rok").val($(this).data("rok"))

        newTable.insertBefore($(this))
        $('#id_2-TOTAL_FORMS').val(parseInt($('#id_2-TOTAL_FORMS').val()) + 1)
        newTable.slideDown()
    })
})($)
