/*
 * Wyniki rankingu autorów (ranking_autorow/results.html): rozwijane menu
 * eksportu.
 */
$(document).ready(function() {
    // Handle dropdown toggle
    $('.dropdown-button').on('click', function(e) {
        e.preventDefault();
        e.stopPropagation();
        $('#export-dropdown').toggleClass('is-open');
    });

    // Close dropdown when clicking outside
    $(document).on('click', function(e) {
        if (!$(e.target).closest('.export-dropdown').length) {
            $('#export-dropdown').removeClass('is-open');
        }
    });
});
