// Wiersze importu pliku POLON: filtry (dyscyplina, grupa stanowisk) wysyłane
// od razu po zmianie. Osobny plik, bo CSP nie pozwala na skrypty inline.
document.addEventListener('DOMContentLoaded', function() {
    const dyscyplinaSelect = document.querySelector('#filter-form select[name="dyscyplina"]');
    if (dyscyplinaSelect) {
        dyscyplinaSelect.addEventListener('change', function() {
            this.form.submit();
        });
    }

    const grupaStanowiskSelect = document.querySelector('#filter-form select[name="grupa_stanowisk"]');
    if (grupaStanowiskSelect) {
        grupaStanowiskSelect.addEventListener('change', function() {
            this.form.submit();
        });
    }
});
