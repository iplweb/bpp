// Klucz sprzętowy (WebAuthn). Formularz [data-klucz="dodaj"|"uzyj"] ma ukryte
// pole „odpowiedz_klucza”; opcje z serwera są w #opcje-klucza (json_script).
// Z atrybutem data-klucz-od-razu pyta o klucz bez klikania w przycisk.
(function () {
    'use strict';

    function naBajty(tekst) {
        var b64 = tekst.replace(/-/g, '+').replace(/_/g, '/');
        return Uint8Array.from(atob(b64), function (z) { return z.charCodeAt(0); });
    }

    function naTekst(bufor) {
        var znaki = '';
        new Uint8Array(bufor).forEach(function (b) { znaki += String.fromCharCode(b); });
        return btoa(znaki).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
    }

    function opisyKluczy(lista) {
        return (lista || []).map(function (k) {
            return Object.assign({}, k, { id: naBajty(k.id) });
        });
    }

    function popros(tryb, opcje, sygnal) {
        var pk = Object.assign({}, opcje.publicKey);
        pk.challenge = naBajty(pk.challenge);
        if (tryb === 'dodaj') {
            pk.user = Object.assign({}, pk.user, { id: naBajty(pk.user.id) });
            pk.excludeCredentials = opisyKluczy(pk.excludeCredentials);
            return navigator.credentials.create({ publicKey: pk, signal: sygnal });
        }
        pk.allowCredentials = opisyKluczy(pk.allowCredentials);
        return navigator.credentials.get({ publicKey: pk, signal: sygnal });
    }

    function doWyslania(tryb, wynik) {
        var r = wynik.response;
        var odpowiedz = { clientDataJSON: naTekst(r.clientDataJSON) };
        if (tryb === 'dodaj') {
            odpowiedz.attestationObject = naTekst(r.attestationObject);
        } else {
            odpowiedz.authenticatorData = naTekst(r.authenticatorData);
            odpowiedz.signature = naTekst(r.signature);
        }
        return JSON.stringify({
            id: wynik.id,
            rawId: naTekst(wynik.rawId),
            type: wynik.type,
            response: odpowiedz
        });
    }

    document.querySelectorAll('form[data-klucz]').forEach(function (formularz) {
        var tryb = formularz.dataset.klucz;
        // Na produkcji minifikacja HTML usuwa z <button> domyślne type="submit".
        var przycisk = formularz.querySelector('button:not([type]), [type="submit"]');
        var blad = formularz.querySelector('[data-klucz-blad]');

        // Kod zwinięty pod formularzem klucza (tylko przy logowaniu).
        var zamiast = document.querySelector('[data-kod-zamiast-klucza]');

        // Brak API: stara przeglądarka albo strona bez https.
        if (!window.PublicKeyCredential) {
            przycisk.disabled = true;
            blad.textContent = formularz.dataset.nieobslugiwane;
            blad.hidden = false;
            if (zamiast) {
                zamiast.open = true;
            }
            return;
        }

        var przerwanie = null;
        var poprzednie = Promise.resolve();

        function przerwij() {
            if (przerwanie) {
                przerwanie.abort();
                przerwanie = null;
            }
        }

        function zapytaj(samoczynnie) {
            przerwij();
            var moje = przerwanie = new AbortController();
            var opcje = JSON.parse(document.getElementById('opcje-klucza').textContent);
            blad.hidden = true;
            // Przeglądarka przyjmuje jedno pytanie naraz: czekamy, aż
            // przerwane się zakończy.
            poprzednie = poprzednie.then(function () {
                return popros(tryb, opcje, moje.signal);
            }).then(function (wynik) {
                if (moje.signal.aborted) {
                    return;
                }
                formularz.elements.odpowiedz_klucza.value = doWyslania(tryb, wynik);
                formularz.submit(); // submit() nie wywołuje ponownie tej obsługi
            }).catch(function (e) {
                if (moje.signal.aborted) {
                    return; // nowe pytanie albo przejście do kodu
                }
                // Anulowanie, upływ czasu, klucz już dodany…
                console.warn('Klucz sprzętowy:', e);
                przycisk.disabled = false;
                // Część przeglądarek nie pozwala pytać bez kliknięcia — to nie
                // błąd użytkownika, zostaje mu przycisk.
                if (samoczynnie) {
                    return;
                }
                blad.textContent = e.name === 'InvalidStateError'
                    ? formularz.dataset.juzDodany
                    : formularz.dataset.nieudane;
                blad.hidden = false;
            });
        }

        formularz.addEventListener('submit', function (zdarzenie) {
            zdarzenie.preventDefault();
            przycisk.disabled = true;
            zapytaj(false);
        });

        if (zamiast) {
            zamiast.addEventListener('toggle', function () {
                if (zamiast.open) {
                    przerwij();
                    przycisk.disabled = false;
                    zamiast.querySelector('[name="kod"]').focus();
                }
            });
        }

        if ('kluczOdRazu' in formularz.dataset) {
            zapytaj(true); // przycisk zostaje czynny: kliknięcie pyta od nowa
        }
    });
}());
