/*
 * Tytuł raportu wyszukiwania edytowalny w miejscu (multiseek/title.html,
 * jinplace). POST z tokenem CSRF z multiseek.csrfToken() (multiseek.js).
 */
$(document).ready(function(){
    $('#edit-activator').on('click', function () {
        $('.bpp-multiseek-title').trigger('click');
    });
    $('.editable').jinplace({
        submitFunction: function(opts, value) {
            return $.ajax(opts.url, {
                type: "post",
                data: {
                    item: opts.attribute, object: opts.object,
                    id: opts.elementId, value: value,
                    csrfmiddlewaretoken: multiseek.csrfToken()
                },
                dataType: 'json'
            });
        }
    });

});
