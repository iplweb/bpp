// Klucz sprzętowy (WebAuthn). Formularz [data-klucz="dodaj"|"uzyj"] ma ukryte
// pole „odpowiedz_klucza”; opcje z serwera są w #opcje-klucza (json_script).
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

    function popros(tryb, opcje) {
        var pk = Object.assign({}, opcje.publicKey);
        pk.challenge = naBajty(pk.challenge);
        if (tryb === 'dodaj') {
            pk.user = Object.assign({}, pk.user, { id: naBajty(pk.user.id) });
            pk.excludeCredentials = opisyKluczy(pk.excludeCredentials);
            return navigator.credentials.create({ publicKey: pk });
        }
        pk.allowCredentials = opisyKluczy(pk.allowCredentials);
        return navigator.credentials.get({ publicKey: pk });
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

        // Brak API: stara przeglądarka albo strona bez https.
        if (!window.PublicKeyCredential) {
            przycisk.disabled = true;
            blad.textContent = formularz.dataset.nieobslugiwane;
            blad.hidden = false;
            return;
        }

        formularz.addEventListener('submit', function (zdarzenie) {
            zdarzenie.preventDefault();
            blad.hidden = true;
            przycisk.disabled = true;
            var opcje = JSON.parse(document.getElementById('opcje-klucza').textContent);
            popros(tryb, opcje).then(function (wynik) {
                formularz.elements.odpowiedz_klucza.value = doWyslania(tryb, wynik);
                formularz.submit(); // submit() nie wywołuje ponownie tej obsługi
            }).catch(function (e) {
                // Anulowanie, upływ czasu, klucz już dodany…
                console.warn('Klucz sprzętowy:', e);
                blad.textContent = e.name === 'InvalidStateError'
                    ? formularz.dataset.juzDodany
                    : formularz.dataset.nieudane;
                blad.hidden = false;
                przycisk.disabled = false;
            });
        });
    });
}());
