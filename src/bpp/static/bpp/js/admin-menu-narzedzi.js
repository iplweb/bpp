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

    // Menu otwiera się pod swoim przyciskiem, od jego lewej krawędzi; gdy nie
    // mieści się w oknie — od prawej krawędzi przycisku, a w ostateczności
    // jest dosuwane do krawędzi okna. Na telefonie menu ma całą szerokość
    // paska (CSS w admin/wydawnictwo/menu_narzedzi.html: pozycja przycisku
    // „static”) — wtedy skrypt nic nie przesuwa.
    var MARGINES = 8;
    function ustaw(details) {
        var menu = details.querySelector(":scope > ul");
        if (!menu) { return; }
        if (getComputedStyle(details.parentElement).position === "static") {
            menu.style.left = "";
            menu.style.right = "";
            return;
        }
        menu.style.left = "0";
        menu.style.right = "auto";
        var szerokosc = document.documentElement.clientWidth;
        var r = menu.getBoundingClientRect();
        if (r.right > szerokosc - MARGINES) {
            menu.style.left = "auto";
            menu.style.right = "0";
            r = menu.getBoundingClientRect();
        }
        if (r.left < MARGINES) {
            var li = details.parentElement.getBoundingClientRect();
            menu.style.right = "auto";
            menu.style.left = (MARGINES - li.left) + "px";
        }
    }
    // „toggle” nie wypływa w górę drzewa — łapiemy je w fazie przechwytywania.
    document.addEventListener("toggle", function (e) {
        var d = e.target;
        if (d.matches && d.matches(".bpp-menu-narzedzi > details") && d.open) {
            ustaw(d);
        }
    }, true);
})();
