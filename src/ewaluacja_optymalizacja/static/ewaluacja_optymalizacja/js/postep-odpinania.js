/**
 * Status optymalizacji z odpinaniem: obsługa znaczników z fragmentu htmx
 * _optimize_unpin_progress.html (dawniej skrypty inline we fragmencie,
 * których ostra CSP nie wykona):
 *
 * - data-przekieruj-na / data-przekieruj-po: przejście pod adres po N ms
 *   (zadanie zakończone pomyślnie),
 * - data-zatrzymaj-polling="<id>": zdjęcie hx-trigger z elementu o tym id
 *   (zadanie gotowe).
 *
 * Uruchamiane przez htmx.onLoad — przy pierwszym załadowaniu strony i po
 * każdej podmianie fragmentu; każdy znacznik obsługiwany jest raz.
 */
(function () {
    function znajdz(root, selektor) {
        var wynik = [];
        if (root.matches && root.matches(selektor)) {
            wynik.push(root);
        }
        if (root.querySelectorAll) {
            root.querySelectorAll(selektor).forEach(function (el) {
                wynik.push(el);
            });
        }
        return wynik;
    }

    function obsluz(root) {
        znajdz(root, "[data-przekieruj-na]").forEach(function (el) {
            if (el.dataset.obsluzone) return;
            el.dataset.obsluzone = "1";
            var opoznienie = parseInt(el.dataset.przekierujPo, 10) || 0;
            setTimeout(function () {
                window.location.href = el.dataset.przekierujNa;
            }, opoznienie);
        });

        znajdz(root, "[data-zatrzymaj-polling]").forEach(function (el) {
            if (el.dataset.obsluzone) return;
            el.dataset.obsluzone = "1";
            // Usuń atrybut hx-trigger żeby zatrzymać polling
            var container = document.getElementById(el.dataset.zatrzymajPolling);
            if (container) {
                container.removeAttribute("hx-trigger");
            }
        });
    }

    htmx.onLoad(obsluz);
})();
