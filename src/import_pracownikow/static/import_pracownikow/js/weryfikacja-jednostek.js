// Przeniesione ze skryptu inline weryfikacja_jednostek.html (CSP bez
// 'unsafe-inline').
// Weryfikacja jednostek: pole-cel widoczne w wierszu zależnie od „Decyzji".
//  - MAPUJ            → widać tylko „Mapuj na" (przeszukiwalna lista jednostek),
//  - AKCEPTUJ (utwórz nową / użyj auto-dopasowania) → widać „Wydział (parent)"
//    z opcją utworzenia w korzeniu (o ile uczelnia używa wydziałów),
//  - POMIŃ            → żadnego pola-celu.
// Wybór wydziału znaczy więc „utwórz nową jednostkę w tym wydziale" i NIE
// ogranicza listy „Mapuj na" (obie pule są niezależne po stronie serwera).
(function () {
    if (window.__bppWeryfikacjaJednostekInit) return;
    window.__bppWeryfikacjaJednostekInit = true;

    // Wartości decyzji i tekst podpowiedzi z atrybutów data-* tagu <script>.
    var skrypt = document.currentScript;
    var D_MAPUJ = skrypt.getAttribute("data-decyzja-mapuj");
    var D_AKCEPTUJ = skrypt.getAttribute("data-decyzja-akceptuj");
    var PLACEHOLDER = skrypt.getAttribute("data-placeholder");

    function pokaz(el, widoczny) {
        if (el) el.style.display = widoczny ? "" : "none";
    }

    function zastosuj(decyzjaSelect) {
        var wiersz = decyzjaSelect.closest("tr");
        if (!wiersz) return;
        var v = decyzjaSelect.value;
        pokaz(wiersz.querySelector(".js-wybrana-wrap"), v === D_MAPUJ);
        pokaz(wiersz.querySelector(".js-wydzial-wrap"), v === D_AKCEPTUJ);
    }

    document.addEventListener("DOMContentLoaded", function () {
        // Select2 na „Mapuj na" — płaska lista wszystkich jednostek jest długa,
        // bez wyszukiwarki trudno trafić we właściwą. Init PRZED ukryciem pól,
        // żeby szerokość policzyła się na widocznym elemencie.
        if (window.jQuery && window.jQuery.fn && window.jQuery.fn.select2) {
            window.jQuery(".js-wybrana").select2({
                width: "100%",
                allowClear: true,
                placeholder: PLACEHOLDER,
                language: "pl"
            });
        }
        document.querySelectorAll(".js-decyzja").forEach(function (sel) {
            zastosuj(sel);
            sel.addEventListener("change", function () {
                zastosuj(sel);
            });
        });
    });
})();
