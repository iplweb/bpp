// Postęp przebiegu „Uzgodnij z PBN” w toku: odświeżany co 3 s,
// po zakończeniu przebiegu strona się przeładowuje (FD#477).
(function () {
    var blok = document.getElementById("uzgodnienie-postep");
    if (!blok) { return; }
    function odswiez() {
        fetch(blok.dataset.url, {credentials: "same-origin"})
            .then(function (r) { return r.json(); })
            .then(function (stan) {
                if (!stan.aktywne) { window.location.reload(); return; }
                document.getElementById("uzgodnienie-etap").textContent =
                    stan.etap || "Oczekuje na uruchomienie…";
                document.getElementById("uzgodnienie-pasek").style.width = stan.postep + "%";
                window.setTimeout(odswiez, 3000);
            })
            .catch(function () { window.setTimeout(odswiez, 10000); });
    }
    window.setTimeout(odswiez, 3000);
})();
