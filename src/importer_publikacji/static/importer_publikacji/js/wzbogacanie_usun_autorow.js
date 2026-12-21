// Wzbogacanie rekordu: potwierdzenie przed usunięciem autorów nieobecnych
// w źródle („tylko w BPP”). Treść pytania w data-potwierdz formularza.
(function () {
    var form = document.getElementById("bpp-usun-autorow-form");
    if (!form) { return; }
    form.addEventListener("submit", function (e) {
        var ile = document.querySelectorAll('input[name="usun_autora"][form="bpp-usun-autorow-form"]:checked').length;
        if (!ile) { return; }
        if (!window.confirm(form.dataset.potwierdz.replace("%(ile)s", ile))) {
            e.preventDefault();
        }
    });
})();
