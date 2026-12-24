// Podgląd wyglądu znaczka metryk pod listą w module redagowania (Uczelnia):
// po zmianie wyboru podmienia obrazek na zrzut wybranej opcji.
(function () {
    "use strict";

    function podepnij(kontener) {
        var lista = kontener.querySelector("select");
        var obrazek = kontener.querySelector(".bpp-podglad-znaczka__obrazek");
        var obrazki;
        try {
            obrazki = JSON.parse(kontener.dataset.obrazki || "{}");
        } catch (blad) {
            console.error("Podgląd znaczka: zła lista obrazków", blad);
            return;
        }
        if (!lista || !obrazek) {
            return;
        }
        lista.addEventListener("change", function () {
            var src = obrazki[lista.value];
            if (src) {
                obrazek.src = src;
            }
        });
    }

    function start() {
        document.querySelectorAll(".bpp-podglad-znaczka").forEach(podepnij);
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", start);
    } else {
        start();
    }
})();
