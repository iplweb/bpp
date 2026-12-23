// Kod z aplikacji: po szóstej cyfrze formularz [data-kod-wyslij-sam] wysyła się
// sam. Kody zapasowe są dłuższe i mają litery — te zatwierdza przycisk.
(function () {
    'use strict';

    document.querySelectorAll('form[data-kod-wyslij-sam]').forEach(function (formularz) {
        var wyslano = false;

        // Enter naciśnięty tuż po wysłaniu nie może wysłać kodu drugi raz:
        // kod działa tylko raz, a druga odpowiedź zgubiłaby zalogowanie.
        formularz.addEventListener('submit', function (zdarzenie) {
            if (wyslano) {
                zdarzenie.preventDefault();
            }
            wyslano = true;
        });

        formularz.elements.kod.addEventListener('input', function () {
            if (!wyslano && /^\d{6}$/.test(this.value.replace(/\s/g, ''))) {
                wyslano = true;
                formularz.submit();
            }
        });
    });
}());
