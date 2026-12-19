// Kreator importu publikacji (index.html): komunikaty błędów HTMX,
// kółko ładowania kroku i przewinięcie do zakładek po podmianie kroku.
// Przeniesione ze skryptu inline szablonu (CSP bez 'unsafe-inline').
// Teksty błędów w języku strony: atrybuty data-* #importer-wizard.
function tekstBledu(klucz) {
    var wizard = document.getElementById('importer-wizard');
    return (wizard && wizard.dataset[klucz]) || '';
}
function showWizardError(msg) {
    var wizard = document.getElementById(
        'importer-wizard'
    );
    if (!wizard) return;
    while (wizard.firstChild) {
        wizard.removeChild(wizard.firstChild);
    }
    var box = document.createElement('div');
    box.className = 'callout alert';
    var strong = document.createElement('strong');
    strong.textContent = msg;
    box.appendChild(strong);
    wizard.appendChild(box);
}
// Kółko, gdy krok ładuje się dłużej niż 200 ms (krótsze by migało).
(function() {
    var trwa = new Set();
    var zegar = null;
    function pokaz(widoczne) {
        var wizard = document.getElementById('importer-wizard');
        var kolko = document.getElementById('wizard-kolko');
        if (!wizard || !kolko) return;
        wizard.classList.toggle('wizard-laduje', widoczne);
        kolko.classList.toggle('widoczne', widoczne);
    }
    document.addEventListener('htmx:beforeSend', function(e) {
        if (e.detail.target.id !== 'importer-wizard') return;
        var xhr = e.detail.xhr;
        trwa.add(xhr);
        clearTimeout(zegar);
        // Wysyłka PDF ma własny pasek postępu (pdf_drop_importer.js) —
        // kółko na środku tylko by go zasłaniało.
        if (e.detail.elt.closest('[data-pdf-postep]')) {
            var wizard = document.getElementById('importer-wizard');
            if (wizard) wizard.classList.add('wizard-laduje');
        } else {
            zegar = setTimeout(function() { pokaz(true); }, 200);
        }
        // loadend przychodzi też po błędzie, przerwaniu i timeoucie.
        xhr.addEventListener('loadend', function() {
            trwa.delete(xhr);
            if (trwa.size) return;
            clearTimeout(zegar);
            pokaz(false);
        });
    });
})();
document.addEventListener('htmx:responseError',
    function(e) {
        showWizardError(
            tekstBledu('bladSerwera')
                .replace('{status}', e.detail.xhr.status)
        );
    }
);
document.addEventListener('htmx:sendError',
    function() {
        showWizardError(
            tekstBledu('bladPolaczenia')
        );
    }
);
document.addEventListener('htmx:afterSettle',
    function(e) {
        if (e.detail.target.id !== 'importer-wizard')
            return;
        // Zakładki kroków stoją nad nagłówkiem kroku — przewijamy do nich.
        var heading = e.detail.target
            .querySelector('.importer-kroki, h4')
            || e.detail.target;
        setTimeout(function() {
            window.bpp.scrollToVisible(heading);
        }, 50);
    }
);

// Kroki kreatora przychodzą jako fragmenty HTMX, a pod CSP bez
// 'unsafe-inline' skrypt inline we fragmencie się nie wykona. Kod kroków
// siedzi więc w plikach ładowanych na stronie głównej i odpala się przez
// ``importerNaFragmencie``: przy pierwszym załadowaniu strony i po każdej
// podmianie HTMX (``htmx:load`` przychodzi dla każdego wstawionego
// elementu). ``init`` dostaje każdy element pasujący do selektora we
// wstawionej treści — dokładnie raz (znacznik na elemencie), więc ponowne
// wywołanie na tym samym DOM-ie (Wstecz, bfcache w Safari) nic nie dubluje.
function importerNaFragmencie(selektor, klucz, init) {
    var znacznik = 'bppImporter_' + klucz;
    function uruchom(korzen) {
        if (!korzen || !korzen.querySelectorAll) return;
        var elementy = Array.prototype.slice.call(
            korzen.querySelectorAll(selektor)
        );
        if (korzen.matches && korzen.matches(selektor)) {
            elementy.unshift(korzen);
        }
        elementy.forEach(function(el) {
            if (el[znacznik]) return;
            el[znacznik] = true;
            try {
                init(el);
            } catch (e) {
                // Nie połykamy po cichu — logujemy. Błąd inicjalizacji
                // jednego kroku nie może zatrzymać obsługi reszty strony.
                console.error('[importer] inicjalizacja „' + klucz
                    + '” nie powiodła się:', e);
            }
        });
    }
    // Pierwsze załadowanie: przez jQuery ready, jak dawne skrypty inline
    // (po inicjalizacji Foundation z bundla).
    jQuery(function() {
        uruchom(document.body);
    });
    document.addEventListener('htmx:load', function(e) {
        uruchom(e.target);
    });
}
