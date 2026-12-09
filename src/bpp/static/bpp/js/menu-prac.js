/*
 * Menu przycisku prac (browse/_menu_prac.html): zamknij kliknięciem obok
 * albo Esc; „Wyszukiwarka z filtrami” przewija do formularza na tej stronie.
 * Menu to element tuż przed tym <script> (document.currentScript), więc
 * plik dołącza się zaraz za każdym menu — także kilka razy na stronie.
 */
// Menu przycisku prac: zamknij kliknięciem obok albo Esc; „Wyszukiwarka
// z filtrami” przewija do formularza na tej stronie.
(function () {
    var skrypt = document.currentScript;
    var menu = skrypt && skrypt.previousElementSibling;
    if (!menu || !menu.matches("details.przycisk-prac__menu")) { return; }
    document.addEventListener("click", function (e) {
        if (menu.open && !menu.contains(e.target)) { menu.open = false; }
    });
    document.addEventListener("keydown", function (e) {
        if (e.key === "Escape" && menu.open) {
            menu.open = false;
            menu.querySelector("summary").focus();
        }
    });
    function podepnijFiltry() {
        var filtry = menu.querySelector(".przycisk-prac__filtry");
        var cel = filtry && document.getElementById(filtry.dataset.kotwica);
        if (!cel) { return; }
        filtry.hidden = false;
        filtry.addEventListener("click", function (e) {
            e.preventDefault();
            menu.open = false;
            if (window.bpp && window.bpp.scrollToVisible) {
                window.bpp.scrollToVisible(cel);
            } else {
                cel.scrollIntoView();
            }
        });
    }
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", podepnijFiltry);
    } else {
        podepnijFiltry();
    }
})();
