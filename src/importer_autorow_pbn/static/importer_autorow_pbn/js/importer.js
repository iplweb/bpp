// Importer autorów z PBN: ignorowanie i powiązywanie naukowców (pojedynczo
// i zbiorczo), tworzenie autorów. Przeniesione ze skryptu inline main.html
// (CSP bez 'unsafe-inline'). Adresy i teksty (z tłumaczeniem) z atrybutów
// data-* tagu <script>.
(function() {
    var skrypt = document.currentScript;
    function t(klucz) {
        // „juzIgnorowany” → atrybut data-t-juz-ignorowany
        var atrybut = 'data-t-' + klucz.replace(/[A-Z]/g, function(z) {
            return '-' + z.toLowerCase();
        });
        return skrypt.getAttribute(atrybut) || '';
    }
    function url(nazwa) {
        return skrypt.getAttribute('data-url-' + nazwa.replace(/_/g, '-'));
    }
    $(document).ready(function() {
        var csrftoken = $('[name=csrfmiddlewaretoken]').val();

        // Handle "show all institutions" checkbox change
        $('#pokaz-wszystkich-checkbox').on('change', function() {
            var currentUrl = new URL(window.location.href);
            if (this.checked) {
                currentUrl.searchParams.set('pokaz_wszystkich', '1');
            } else {
                currentUrl.searchParams.delete('pokaz_wszystkich');
            }
            // Reset to first page when changing filter
            currentUrl.searchParams.delete('page');
            window.location.href = currentUrl.toString();
        });

        // Handle ignore button click
        $('.ignore-forever').on('click', function() {
            var scientistId = $(this).data('scientist-id');
            var scientistName = $(this).data('scientist-name');

            $('#ignore-scientist-id').val(scientistId);
            $('#ignore-scientist-name').text(scientistName);
            $('#ignoreModal').foundation('open');
        });

        // Confirm ignore
        $('#confirm-ignore').on('click', function() {
            var $przycisk = $(this).prop('disabled', true);
            var scientistId = $('#ignore-scientist-id').val();
            var reason = $('textarea[name="reason"]').val();

            $.ajax({
                url: url('ignore_scientist').replace('PLACEHOLDER', scientistId),
                type: 'POST',
                data: {
                    'reason': reason,
                    'csrfmiddlewaretoken': csrftoken
                },
                success: function(response) {
                    if (response.status === 'success') {
                        // Remove the row
                        $('tr[data-scientist-id="' + scientistId + '"]').fadeOut();
                        $('#ignoreModal').foundation('close');
                        // Show success message
                        alert(t('zignorowany'));
                    } else if (response.status === 'already_ignored') {
                        alert(t('juzIgnorowany'));
                    }
                },
                error: function() {
                    alert(t('bladIgnorowania'));
                },
                complete: function() {
                    $przycisk.prop('disabled', false);
                }
            });
        });

        // Handle link button click
        $('.link-to-existing').on('click', function() {
            var scientistId = $(this).data('scientist-id');
            var autorId = $(this).data('autor-id');
            var autorName = $(this).data('autor-name');

            $('#link-scientist-id').val(scientistId);
            $('#link-autor-id').val(autorId);
            $('#link-autor-name').text(autorName);
            $('#linkModal').foundation('open');
        });

        // Confirm link
        $('#confirm-link').on('click', function() {
            var $przycisk = $(this).prop('disabled', true);
            var scientistId = $('#link-scientist-id').val();
            var autorId = $('#link-autor-id').val();

            $.ajax({
                url: url('link_scientist').replace('PLACEHOLDER', scientistId),
                type: 'POST',
                data: {
                    'autor_id': autorId,
                    'csrfmiddlewaretoken': csrftoken
                },
                success: function(response) {
                    if (response.status === 'success') {
                        // Reload the page to show updated data
                        location.reload();
                    } else {
                        alert(t('blad') + ' ' + response.message);
                    }
                },
                error: function() {
                    alert(t('bladPowiazania'));
                },
                complete: function() {
                    $przycisk.prop('disabled', false);
                }
            });
        });

        // Handle link all button
        $('#link-all-btn').on('click', function() {
            $('#linkAllModal').foundation('open');
        });

        // Confirm link all
        $('#confirm-link-all').on('click', function() {
            $(this).prop('disabled', true).text(t('powiazywanie'));

            $.ajax({
                url: url('link_all_scientists') + window.location.search,
                type: 'POST',
                data: {
                    'csrfmiddlewaretoken': csrftoken
                },
                success: function(response) {
                    if (response.status === 'success') {
                        if (response.errors && response.errors.length > 0) {
                            alert(t('powiazano') + ' ' + response.linked_count + '\n\n' + t('bledy') + '\n' + response.errors.join('\n'));
                        } else {
                            alert(t('pomyslniePowiazano') + ' ' + response.linked_count);
                        }
                        location.reload();
                    }
                },
                error: function() {
                    alert(t('bladPowiazaniaWszystkich'));
                    $('#confirm-link-all').prop('disabled', false).text(t('powiazWszystkich'));
                }
            });
        });

        // Handle create all button
        $('#create-all-unmatched-btn').on('click', function() {
            $('#createAllModal').foundation('open');
        });

        // Confirm create all
        $('#confirm-create-all').on('click', function() {
            $(this).prop('disabled', true).text(t('tworzenie'));

            $.ajax({
                url: url('create_all_unmatched') + window.location.search,
                type: 'POST',
                data: {
                    'csrfmiddlewaretoken': csrftoken
                },
                success: function(response) {
                    if (response.status === 'success') {
                        if (response.errors && response.errors.length > 0) {
                            alert(t('utworzono') + ' ' + response.created_count + '\n\n' + t('bledy') + '\n' + response.errors.join('\n'));
                        } else {
                            alert(t('pomyslnieUtworzono') + ' ' + response.created_count);
                        }
                        location.reload();
                    }
                },
                error: function() {
                    alert(t('bladTworzenia'));
                    $('#confirm-create-all').prop('disabled', false).text(t('utworzWszystkich'));
                }
            });
        });
    });
})();
