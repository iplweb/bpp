/**
 * Rozwijane menu narzędzi w pasku formularza rekordu (PBN, Wzbogać): zamykanie
 * kliknięciem obok i klawiszem Esc, przesuwanie menu wystającego poza okno.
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
    // Wyśrodkowane menu przy krawędzi okna przesuwamy tak, żeby było całe widoczne.
    document.addEventListener("toggle", function (e) {
        var d = e.target;
        if (!d.matches || !d.matches(".bpp-menu-narzedzi > details") || !d.open) { return; }
        var ul = d.querySelector(":scope > ul");
        // Telefon: menu na całą szerokość paska (CSS w menu_narzedzi.html,
        // przycisk ma position: static) — nie przesuwamy.
        if (getComputedStyle(d.parentElement).position === "static") {
            ul.style.marginLeft = "";
            return;
        }
        ul.style.marginLeft = "0px";
        var r = ul.getBoundingClientRect(), margines = 8, przesun = 0;
        if (r.right > window.innerWidth - margines) { przesun = window.innerWidth - margines - r.right; }
        if (r.left + przesun < margines) { przesun = margines - r.left; }
        ul.style.marginLeft = przesun + "px";
    }, true);
})();
