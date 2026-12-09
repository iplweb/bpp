/*
 * Tytuł raportu wyszukiwania edytowalny w miejscu (multiseek/title.html,
 * jinplace).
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
                    id: opts.elementId, value: value
                },
                dataType: 'json'
            });
        }
    });

});
