// Wzbogacanie rekordu, tabela autorów. Przyciski „Usuń zaznaczonych autorów”
// (nad i pod tabelą) są nieaktywne, dopóki nic nie zaznaczono; przed
// wysłaniem pytamy o potwierdzenie (treść w data-potwierdz formularza).
// „Zaznacz wszystkich nadmiarowych” zaznacza / odznacza wszystkie pola.
(function () {
    var form = document.getElementById("bpp-usun-autorow-form");
    if (!form) { return; }
    var przyciski = document.querySelectorAll(".bpp-usun-autorow-przycisk");
    var zaznaczWszystkich = document.querySelectorAll(".bpp-zaznacz-nadmiarowych");
    var pola = document.querySelectorAll('input[name="usun_autora"][form="bpp-usun-autorow-form"]');

    function ileZaznaczonych() {
        return Array.prototype.filter.call(pola, function (p) { return p.checked; }).length;
    }
    function odswiez() {
        var ile = ileZaznaczonych();
        Array.prototype.forEach.call(przyciski, function (b) { b.disabled = ile === 0; });
        Array.prototype.forEach.call(zaznaczWszystkich, function (b) {
            b.textContent = ile === pola.length ? b.dataset.odznacz : b.dataset.zaznacz;
        });
    }

    Array.prototype.forEach.call(pola, function (p) { p.addEventListener("change", odswiez); });
    Array.prototype.forEach.call(zaznaczWszystkich, function (b) {
        b.addEventListener("click", function () {
            var wszystkie = ileZaznaczonych() !== pola.length;
            Array.prototype.forEach.call(pola, function (p) { p.checked = wszystkie; });
            odswiez();
        });
    });
    odswiez();

    form.addEventListener("submit", function (e) {
        var ile = ileZaznaczonych();
        if (!ile || !window.confirm(form.dataset.potwierdz.replace("%(ile)s", ile))) {
            e.preventDefault();
        }
    });
})();
