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

    // Zaznaczanie osób do zapisu (podgląd importu z API).
    const zapisForm = document.getElementById('zapis-form');
    if (zapisForm) {
        const przycisk = document.getElementById('zapisz-zaznaczone');
        const licznik = document.getElementById('ile-zaznaczonych');
        const pola = Array.from(zapisForm.querySelectorAll('input[name="wiersz"]'));
        const odswiez = function() {
            const ile = pola.filter(function(p) { return p.checked; }).length;
            licznik.textContent = '(' + ile + ')';
            przycisk.disabled = ile === 0;
        };
        zapisForm.addEventListener('change', odswiez);
        document.getElementById('zaznacz-widoczne').addEventListener('click', function() {
            pola.forEach(function(p) {
                if (!('tylkoRecznie' in p.dataset)) {
                    p.checked = true;
                }
            });
            odswiez();
        });
        // Po „Wstecz” przeglądarka przywraca zaznaczenie bez zdarzenia change.
        window.addEventListener('pageshow', odswiez);
        odswiez();
    }
});
