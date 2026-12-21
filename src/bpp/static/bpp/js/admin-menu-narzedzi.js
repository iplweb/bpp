/**
 * Rozwijane menu narzędzi w pasku formularza rekordu (PBN, Wzbogać): zamykanie\n * kliknięciem obok i klawiszem Esc.
 *
 * Dawniej skrypt inline w admin/wydawnictwo/menu_narzedzi.html (ostra CSP, docs/deweloper/csp.md).
 */
(function () {
    if (window.bppMenuNarzedzi) { return; }
    window.bppMenuNarzedzi = true;
    function zamknij(oprocz) {
        document.querySelectorAll(".bpp-menu-narzedzi > details[open]").forEach(function (d) {
            if (d !== oprocz) { d.removeAttribute("open"); }
        });
    }
    document.addEventListener("click", function (e) {
        zamknij(e.target.closest(".bpp-menu-narzedzi > details"));
    });
    document.addEventListener("keydown", function (e) {
        if (e.key === "Escape") { zamknij(null); }
    });
})();
