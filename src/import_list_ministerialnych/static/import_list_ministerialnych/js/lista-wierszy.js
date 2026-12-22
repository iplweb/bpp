// Wiersze importu listy ministerialnej: przyciski przełączające filtry
// i wyszukiwanie wysyłane z opóźnieniem. Przeniesione ze skryptu inline
// i atrybutu oninput w wierszimportulistyministerialnej_list.html (CSP bez
// 'unsafe-inline').
// Event delegation for toggle filter buttons
document.addEventListener('click', function(e) {
    var btn = e.target.closest('[data-action="toggle-filter"]');
    if (btn) {
        e.preventDefault();
        var filterName = btn.dataset.filterName;
        var form = document.getElementById('filter-form');
        var input = form.querySelector('input[name="' + filterName + '"]');

        // Toggle the value
        input.value = input.value === '1' ? '0' : '1';

        // Submit the form
        form.submit();
    }
});

// Debounce function for search input (pole z data-szukaj-z-opoznieniem;
// dawniej atrybut oninput="handleSearchInput()")
var searchTimeout;
function handleSearchInput() {
    clearTimeout(searchTimeout);
    searchTimeout = setTimeout(function() {
        document.getElementById('filter-form').submit();
    }, 500);
}
document.addEventListener('input', function(e) {
    if (e.target.closest && e.target.closest('[data-szukaj-z-opoznieniem]')) {
        handleSearchInput();
    }
});
