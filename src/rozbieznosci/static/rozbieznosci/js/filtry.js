/**
 * Rozbieżności: zmiana pola filtra wysyła formularz #rozb-filtry bez
 * klikania „Filtruj”. Wyjątek: pola wyboru charakteru — żeby dało się
 * zaznaczyć kilka, zastosowanie następuje po zamknięciu popupa.
 * Dawniej skrypt inline.
 */
(function () {
    var form = document.getElementById("rozb-filtry");
    if (!form) return;
    var charDirty = false;
    form.addEventListener("change", function (e) {
        if (e.target.name === "charaktery_formalne") {
            charDirty = true;
            return;
        }
        form.requestSubmit();
    });
    var details = form.querySelector("details.rozb-charaktery");
    if (details) {
        details.addEventListener("toggle", function () {
            if (!details.open && charDirty) {
                charDirty = false;
                form.requestSubmit();
            }
        });
    }
})();
