// Wzbogacanie rekordu, tabela autorów: przycisk „Usuń zaznaczonych autorów”
// jest nieaktywny, dopóki nic nie zaznaczono; przed wysłaniem pyta
// o potwierdzenie (treść w data-potwierdz formularza).
(function () {
    var form = document.getElementById("bpp-usun-autorow-form");
    if (!form) { return; }
    var przycisk = document.getElementById("bpp-usun-autorow-przycisk");
    var pola = document.querySelectorAll('input[name="usun_autora"][form="bpp-usun-autorow-form"]');

    function ileZaznaczonych() {
        return Array.prototype.filter.call(pola, function (p) { return p.checked; }).length;
    }
    function odswiez() { przycisk.disabled = ileZaznaczonych() === 0; }

    Array.prototype.forEach.call(pola, function (p) { p.addEventListener("change", odswiez); });
    odswiez();

    form.addEventListener("submit", function (e) {
        var ile = ileZaznaczonych();
        if (!ile || !window.confirm(form.dataset.potwierdz.replace("%(ile)s", ile))) {
            e.preventDefault();
        }
    });
})();
