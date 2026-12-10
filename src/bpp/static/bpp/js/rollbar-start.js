/*
 * Rollbar front-end (rollbar.html). Konfiguracja z atrybutów data-* tego
 * <script>: data-access-token, data-environment, data-code-version.
 * Filtr szumu: window.bppFiltryBledow z filtry-bledow.js.
 */
(function () {
    var skrypt = document.currentScript;
    if (!skrypt) return;
    var _rollbarConfig = {
        accessToken: skrypt.getAttribute("data-access-token"),
        captureUncaught: true,
        captureUnhandledRejections: true,
        checkIgnore: function (isUncaught, args, payload) {
            var filtry = window.bppFiltryBledow;
            if (!filtry) {
                // Skrypt filtra się nie załadował — raportujemy wszystko,
                // tak jak przed jego wprowadzeniem.
                return false;
            }
            try {
                return filtry.czyPominac(payload, window.location.origin);
            } catch (e) {
                // Błąd w samym filtrze NIE może wyciszyć raportu —
                // filtr, który przez własną awarię chowa prawdziwe
                // błędy, jest gorszy niż brak filtra.
                return false;
            }
        },
        payload: {
            environment: skrypt.getAttribute("data-environment"),
            client: {
                javascript: {
                    code_version: skrypt.getAttribute("data-code-version"),
                    source_map_enabled: false,
                },
            },
        },
    };
    var ns = window.Rollbar || window.rollbar;
    if (ns && typeof ns.init === "function") {
        window.Rollbar = ns.init(_rollbarConfig);
    }
})();
