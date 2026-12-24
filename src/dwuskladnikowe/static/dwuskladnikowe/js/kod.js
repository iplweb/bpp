// Kod z aplikacji. Pole w [data-kod-kratki] dostaje sześć kratek na cyfry;
// [data-kod-przelacz] zamienia je na zwykłe pole na kod zapasowy. Po szóstej cyfrze
// formularz [data-kod-wyslij-sam] wysyła się sam. Kody zapasowe są dłuższe
// i mają litery — te zatwierdza przycisk.
(function () {
    'use strict';

    var CYFR = 6;

    function kratki(pudelko) {
        var pole = pudelko.querySelector('[name="kod"]');
        var formularz = pole.form;
        var przelacz = formularz.querySelector('[data-kod-przelacz]');
        var etykieta = formularz.querySelector('label[for="' + pole.id + '"]');
        var rzad = document.createElement('div');
        var czynne = false;
        rzad.className = 'kod-kratki';
        rzad.setAttribute('aria-hidden', 'true'); // czytnik ekranu czyta pole
        for (var i = 0; i < CYFR; i++) {
            rzad.appendChild(document.createElement('span'));
        }

        function rysuj() {
            var teraz = Math.min(pole.value.length, CYFR - 1);
            Array.from(rzad.children).forEach(function (kratka, nr) {
                var cyfra = pole.value.charAt(nr);
                if (kratka.textContent !== cyfra) {
                    kratka.textContent = cyfra;
                }
                kratka.className = 'kod-kratka' + (cyfra ? ' kod-kratka--pelna' : '') +
                    (nr === teraz ? ' kod-kratka--teraz' : '');
            });
        }

        function naKoniec() {
            if (czynne) {
                pole.setSelectionRange(pole.value.length, pole.value.length);
            }
        }

        function ustaw(tak) {
            czynne = tak;
            pudelko.classList.toggle('kod-pole--czynne', tak);
            pole.inputMode = tak ? 'numeric' : 'text';
            if (tak) {
                pudelko.insertBefore(rzad, pole);
                rysuj();
            } else {
                rzad.remove();
            }
            if (przelacz) {
                var d = przelacz.dataset;
                przelacz.hidden = false;
                przelacz.textContent = tak ? d.naZapasowy : d.naKratki;
                etykieta.textContent = tak ? d.etykietaKratki : d.etykietaZapasowy;
            }
        }

        pole.addEventListener('input', function () {
            if (!czynne) {
                return;
            }
            // Litery: ktoś wpisuje albo wkleił kod zapasowy.
            if (przelacz && /[a-z]/i.test(pole.value)) {
                ustaw(false);
                return;
            }
            var cyfry = pole.value.replace(/\D/g, '').slice(0, CYFR);
            if (cyfry !== pole.value) {
                pole.value = cyfry;
            }
            rysuj();
        });
        // Cyfry dopisujemy i kasujemy zawsze od końca — tak, jak widać.
        ['focus', 'click', 'keyup'].forEach(function (nazwa) {
            pole.addEventListener(nazwa, naKoniec);
        });
        if (przelacz) {
            przelacz.addEventListener('click', function () {
                pole.value = '';
                ustaw(!czynne);
                pole.focus();
            });
        }
        ustaw(true);
    }

    document.querySelectorAll('[data-kod-kratki]').forEach(kratki);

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
