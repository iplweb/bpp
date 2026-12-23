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

    // Osoby spoza POL-on: przyciski działają dopiero po zaznaczeniu osób.
    ['spoza-form', 'zalatwione-form'].forEach(function(id) {
        const form = document.getElementById(id);
        if (!form) {
            return;
        }
        const odswiez = function() {
            const ile = form.querySelectorAll('input[name="autor"]:checked').length;
            form.querySelectorAll('[data-wymaga-zaznaczenia]').forEach(function(p) {
                p.disabled = ile === 0;
            });
            const licznik = form.querySelector('#ile-spoza');
            if (licznik) {
                licznik.textContent = 'Zaznaczono osób: ' + ile;
            }
        };
        form.addEventListener('change', odswiez);
        window.addEventListener('pageshow', odswiez);
        odswiez();
    });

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
