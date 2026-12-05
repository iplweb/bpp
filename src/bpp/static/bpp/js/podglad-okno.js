// Okienko podglądu strony autora (bpp/_podglad_okno.html). Przycisk lub link
// sam kieruje treść do ramki (formtarget / target) — tu tylko otwieramy okienko.
(function () {
    "use strict";
    var okno = document.getElementById("podglad-okno");
    if (!okno || typeof okno.showModal !== "function") return;
    var ramka = okno.querySelector("iframe");

    document.addEventListener("click", function (e) {
        if (e.target.closest("[data-podglad-zamknij]") || e.target === okno) {
            okno.close();
        } else if (e.target.closest("[data-podglad-strony]") && !okno.open) {
            okno.showModal();
        }
    });
    // Przy następnym otwarciu nie pokazuj przez chwilę starej treści.
    okno.addEventListener("close", function () {
        ramka.contentWindow.location.replace("about:blank");
    });
})();
