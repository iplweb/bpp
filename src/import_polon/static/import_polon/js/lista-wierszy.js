// Wiersze importu pliku POLON: przycisk „Pokaż/Ukryj” tabeli
// niedopasowanych i filtry wysyłane od razu po zmianie. Przeniesione ze
// skryptów inline wierszimportuplikupolon_list.html (CSP bez
// 'unsafe-inline'); każda część sprawdza, czy jej elementy są na stronie.
document.addEventListener('DOMContentLoaded', function() {
    const toggleBtn = document.getElementById('toggle-unmatched');
    if (!toggleBtn) return;
    const toggleText = document.getElementById('toggle-text');
    const container = document.getElementById('unmatched-table-container');

    toggleBtn.addEventListener('click', function() {
        if (container.style.display === 'none') {
            container.style.display = 'block';
            toggleText.textContent = 'Ukryj';
        } else {
            container.style.display = 'none';
            toggleText.textContent = 'Pokaż';
        }
    });
});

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

    const pokazTylkoRozniceCheckbox = document.querySelector('#filter-form input[name="pokaz_tylko_roznice"]');
    if (pokazTylkoRozniceCheckbox) {
        pokazTylkoRozniceCheckbox.addEventListener('change', function() {
            this.form.submit();
        });
    }
});
