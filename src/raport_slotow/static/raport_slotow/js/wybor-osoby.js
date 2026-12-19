/**
 * Formularz raportu slotów autora: wpisanie wartości w pole „slot”
 * zaznacza „zbierz prace do wysokości slotu”, a wyczyszczenie (albo 0) —
 * „wszystkie prace”.
 */
(function () {
    "use strict";

    function zaznacz(wartosc) {
        var radio = document.querySelector(
            'input[name="dzialanie"][value="' + wartosc + '"]'
        );
        if (radio) {
            radio.click();
        }
    }

    function start() {
        var slot = document.getElementById("id_slot");
        if (!slot) {
            return;
        }
        slot.addEventListener("change", function () {
            var wartosc = slot.value.trim();
            if (wartosc !== "" && Number(wartosc) !== 0) {
                zaznacz("slot");
            } else {
                zaznacz("wszystko");
            }
        });
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", start);
    } else {
        start();
    }
})();
