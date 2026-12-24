/*
 * Podgląd konfiguratora wyglądu (bare.html, PODGLAD_MOTYWU): motyw wstawia
 * konfigurator do <style id="bpp-motyw-podglad">. CSS bierzemy od razu
 * z okna konfiguratora (ta sama domena), zanim ruszy JS Foundation, który
 * przy starcie odczytuje z CSS-a breakpointy. Ładowany synchronicznie
 * w <head>, zaraz po tym <style>.
 */
(function () {
    // Dev: przeładowanie strony z django-dev-helpers trzyma stałe połączenie
    // (SSE). Kilkanaście podglądów wyczerpałoby limit 6 połączeń przeglądarki
    // na host — w podglądzie wyłączamy je (na produkcji tego skryptu nie ma).
    var Oryginalny = window.EventSource;
    if (!Oryginalny) return;
    window.EventSource = function (adres, opcje) {
        if (String(adres).indexOf("/__dev_reload__/") === 0) {
            return { close: function () {}, addEventListener: function () {} };
        }
        return new Oryginalny(adres, opcje);
    };
})();

(function () {
    try {
        // window.top — także strony w ramkach zagnieżdżonych (wyniki multiseek).
        if (window.top !== window && window.top.BppKonfiguratorCss) {
            // Wersja (jasna/ciemna) z atrybutu ramki konfiguratora.
            var okno = window;
            while (okno.parent !== window.top) {
                okno = okno.parent;
            }
            var ramka = okno.frameElement;
            var warianty = window.top.BppKonfiguratorCssWarianty || {};
            document.getElementById("bpp-motyw-podglad").textContent =
                (ramka && warianty[ramka.getAttribute("data-wariant")]) ||
                window.top.BppKonfiguratorCss;
        }
    } catch (e) {
        // Rodzic z innej domeny — zostaje pusty <style>.
        if (e.name !== "SecurityError") throw e;
    }
})();
