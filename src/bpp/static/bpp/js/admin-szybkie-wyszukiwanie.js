/**
 * Szybkie wyszukiwanie w nagłówku panelu /admin/ (select2 global_nav_value):
 * przejście do wybranego rekordu, fokus na polu wyszukiwania po otwarciu,
 * skrót klawiszowy „/”.
 *
 * Ładowany zaraz za formularzem (admin/base_site.html, blok nav-global),
 * więc pole już istnieje. Dawniej skrypt inline (ostra CSP).
 */
(function($){
    // Handle select2 change event
    $(':input[name$=global_nav_value]').on('change', function () {
        var $select = $(this);
        var $container = $select.next('.select2-container');

        // Close dropdown immediately
        $select.select2('close');

        // Disable select to prevent further interaction
        $select.prop('disabled', true);

        // Add loading state to container
        $container.addClass('select2-loading');

        // Change cursor to waiting
        $('body').css('cursor', 'wait');

        // Perform redirect (encode value to avoid
        // reinterpreting DOM text as part of the URL/markup)
        location.href = "/global-nav-redir/" +
            encodeURIComponent($(this).val()) +
            "?source=admin";
    });

    // Function to focus on Select2 search field
    function focusSelect2SearchField() {
        // Try multiple strategies with increasing delays
        var attempts = [0, 50, 150];
        var attemptIndex = 0;

        function tryFocus() {
            setTimeout(function() {
                // Try different selectors
                var $search1 = $('.select2-container--open .select2-search__field');
                var $search2 = $('.select2-search--dropdown .select2-search__field');
                var $search3 = $('input.select2-search__field:visible');

                // Try to find the search field
                var $search = $search1.length ? $search1 : ($search2.length ? $search2 : $search3);

                if ($search.length > 0) {
                    // Force focus
                    $search[0].focus();
                    $search.trigger('focus');
                    $search.select();
                } else {
                    // If not found and more attempts available, try again
                    if (attemptIndex < attempts.length - 1) {
                        attemptIndex++;
                        tryFocus();
                    }
                }
            }, attempts[attemptIndex]);
        }

        tryFocus();
    }

    // Focus search field on any open (click or hotkey)
    var $select = $('#id_global_nav_value');
    $select.on('select2:open', function() {
        focusSelect2SearchField();
    });

    // FD#526: opening the admin menu closes the quick
    // search suggestions, so they never cover the menu.
    // touchstart: on touch screens the menu opens
    // without any mouse event (admin-menu-dotyk.js).
    $('#navigation-menu > li').on(
        'mouseenter focusin touchstart',
        function() {
            var s2 = $select.data('select2');
            if (s2 && s2.isOpen()) {
                $select.select2('close');
            }
        }
    );

    // Add "/" hotkey to open global search
    $(document).on('keydown', function(e) {
        // Don't trigger if user is typing in an input/textarea
        if ($(e.target).is('input, textarea, select')) {
            return;
        }

        // Check for "/" key
        if (e.key === '/') {
            e.preventDefault();

            // Find the select2 container and open it
            if ($select.length > 0) {
                // Open the dropdown (focus will be handled by select2:open event)
                $select.select2('open');
            }
        }
    });
})(django.jQuery || $);
