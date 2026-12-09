/*
 * Przełącznik trybu kolorów (top_bar.html): wybór z localStorage jako
 * atrybut elementu html PRZED arkuszami stylów — bez mignięcia jasnej
 * strony. Brak wpisu = jak system. Ładowany synchronicznie w <head>
 * (bare.html); obsługę kliknięć ma tryb-kolorow.js.
 */
(function () {
    try {
        var tryb = window.localStorage.getItem("bpp-tryb-kolorow");
        if (tryb === "jasny" || tryb === "ciemny") {
            document.documentElement.setAttribute("data-tryb-kolorow", tryb);
        }
    } catch (e) {
        // localStorage zablokowany (np. tryb prywatny) — zostaje tryb systemu.
        if (e.name !== "SecurityError") throw e;
    }
})();
