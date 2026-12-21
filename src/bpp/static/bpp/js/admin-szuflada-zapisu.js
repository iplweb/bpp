/**
 * Dolny pasek przycisków formularza (grp-submit-row) na telefonie: zamiast
 * kilku rzędów przycisków widać „Zapisz” i „Więcej”, który wysuwa resztę
 * przycisków w szufladzie (lista jeden pod drugim).
 *
 * Skrypt tylko dokłada przycisk „Więcej” i przełącza klasę
 * ``bpp-szuflada-otwarta``; co jest widać przy jakiej szerokości, decyduje
 * CSS (_admin-waskie-ekrany.scss). Na szerszym ekranie przycisk jest ukryty,
 * a pasek wygląda jak dawniej.
 */
(function () {
    "use strict";

    // Przy tylu przyciskach (lub mniej) pasek mieści się w jednym rzędzie.
    var NAJWYZEJ_BEZ_SZUFLADY = 3;

    function przygotuj(pasek) {
        var lista = pasek.querySelector(":scope > ul");
        if (!lista || pasek.querySelector(".bpp-szuflada-przelacznik")) {
            return;
        }
        var pozycje = lista.querySelectorAll(":scope > li");
        if (pozycje.length <= NAJWYZEJ_BEZ_SZUFLADY) {
            return;
        }
        var glowny = lista.querySelector('input[name="_save"]');
        if (!glowny) {
            return;
        }
        glowny.closest("li").classList.add("bpp-szuflada-glowny");

        if (!lista.id) {
            lista.id = "bpp-szuflada-zapisu";
        }
        var li = document.createElement("li");
        li.className = "bpp-szuflada-przelacznik";
        // <input type="button"> jak „Tamże” i „Toż” — ten sam wygląd paska.
        var przycisk = document.createElement("input");
        przycisk.type = "button";
        przycisk.className = "grp-button";
        przycisk.setAttribute("aria-expanded", "false");
        przycisk.setAttribute("aria-controls", lista.id);
        przycisk.value = "Więcej ▴";
        li.appendChild(przycisk);
        lista.appendChild(li);
        pasek.classList.add("bpp-szuflada");

        function ustaw(otwarta) {
            pasek.classList.toggle("bpp-szuflada-otwarta", otwarta);
            przycisk.setAttribute("aria-expanded", otwarta ? "true" : "false");
            przycisk.value = otwarta ? "Zwiń ▾" : "Więcej ▴";
        }

        przycisk.addEventListener("click", function () {
            ustaw(!pasek.classList.contains("bpp-szuflada-otwarta"));
        });
        document.addEventListener("keydown", function (e) {
            if (e.key === "Escape") {
                ustaw(false);
            }
        });
        document.addEventListener("click", function (e) {
            if (!pasek.contains(e.target)) {
                ustaw(false);
            }
        });
    }

    function start() {
        document.querySelectorAll(".grp-submit-row").forEach(przygotuj);
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", start);
    } else {
        start();
    }
})();
