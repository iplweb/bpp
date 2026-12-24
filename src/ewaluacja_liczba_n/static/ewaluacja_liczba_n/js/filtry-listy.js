/**
 * Listy liczby N (autorzy_list.html, udzialy_za_calosc_list.html): fokus
 * w polu wyszukiwania i automatyczne wysyłanie formularza filtrów.
 * Dawniej skrypt inline (ten sam w obu szablonach).
 */
document.addEventListener('DOMContentLoaded', function() {
    // Auto-focus on search input
    var searchInput = document.getElementById('search-input');
    if (searchInput) {
        searchInput.focus();
        // Move cursor to end of input if there's existing text
        var val = searchInput.value;
        searchInput.value = '';
        searchInput.value = val;
    }

    // Auto-submit form on select change
    var autoSubmitElements = document.querySelectorAll('.auto-submit');
    autoSubmitElements.forEach(function(element) {
        element.addEventListener('change', function() {
            document.getElementById('filter-form').submit();
        });
    });

    // Auto-submit form on search input with debounce
    var searchTimer = null;

    if (searchInput) {
        searchInput.addEventListener('input', function() {
            clearTimeout(searchTimer);
            searchTimer = setTimeout(function() {
                document.getElementById('filter-form').submit();
            }, 500); // Wait 500ms after user stops typing
        });

        // Also submit on Enter key
        searchInput.addEventListener('keypress', function(e) {
            if (e.key === 'Enter') {
                clearTimeout(searchTimer);
                document.getElementById('filter-form').submit();
            }
        });
    }
});
