/*
 * Token CSRF dla formularzy „szukaj” wysyłanych do BuildSearch
 * (/bpp/build_search/) ze stron przeglądania: autor, jednostka, źródło,
 * wydawca, uczelnia, przyciski „Pokaż wszystkie prace”, wykresy lat.
 *
 * Te strony są współdzielone przez cache_publiczny, więc NIE mogą zawierać
 * tokenu CSRF w HTML-u. Skrypt przechwytuje wysyłkę takiego formularza,
 * pobiera token z niecache'owanego endpointu (<action>token/), dokleja
 * ukryte pole csrfmiddlewaretoken i wysyła formularz ponownie, zachowując
 * kliknięty przycisk (np. name=rok na wykresie).
 *
 * Token pobieramy przy każdej wysyłce: po zalogowaniu Django rotuje token,
 * więc pole z poprzedniej wysyłki (np. strona przywrócona z bfcache) byłoby
 * nieaktualne.
 */
(function () {

    "use strict";

    // FD 669: teksty po polsku jako msgid; po angielsku z katalogu
    // jsi18n-en.js (window.gettext).
    function _(tekst) {
        return window.gettext ? window.gettext(tekst) : tekst;
    }

    var SCIEZKA = "/build_search/";
    var BLAD = _(
        "Nie udało się przygotować wyszukiwania. Odśwież stronę " +
        "i spróbuj ponownie."
    );

    function doBuildSearch(form) {
        if (!(form instanceof HTMLFormElement)) {
            return false;
        }
        if ((form.getAttribute("method") || "").toLowerCase() !== "post") {
            return false;
        }
        var adres = new URL(form.action, window.location.href);
        return adres.origin === window.location.origin &&
            adres.pathname.slice(-SCIEZKA.length) === SCIEZKA;
    }

    function ustawToken(form, token) {
        var pole = form.querySelector(
            'input[type="hidden"][name="csrfmiddlewaretoken"]'
        );
        if (!pole) {
            pole = document.createElement("input");
            pole.type = "hidden";
            pole.name = "csrfmiddlewaretoken";
            form.appendChild(pole);
        }
        pole.value = token;
    }

    function wyslijPonownie(form, przycisk) {
        form.dataset.tokenGotowy = "1";
        if (typeof form.requestSubmit === "function") {
            // requestSubmit(przycisk) wymaga, by przycisk należał do formularza
            // (także przez atrybut form=); inaczej rzuca wyjątek.
            if (przycisk && przycisk.form === form) {
                form.requestSubmit(przycisk);
            } else {
                form.requestSubmit();
            }
            return;
        }
        // Stare przeglądarki: form.submit() gubi kliknięty przycisk, więc
        // przenosimy jego name/value do ukrytego pola.
        if (przycisk && przycisk.name) {
            var pole = document.createElement("input");
            pole.type = "hidden";
            pole.name = przycisk.name;
            pole.value = przycisk.value;
            form.appendChild(pole);
        }
        delete form.dataset.tokenGotowy;
        form.submit();
    }

    window.addEventListener("submit", function (e) {
        var form = e.target;
        if (!doBuildSearch(form)) {
            return;
        }
        if (form.dataset.tokenGotowy === "1") {
            // Druga wysyłka — token już doklejony, przepuszczamy.
            delete form.dataset.tokenGotowy;
            return;
        }
        e.preventDefault();
        e.stopImmediatePropagation();
        var przycisk = e.submitter || null;
        var adresTokenu = new URL("token/", new URL(form.action,
            window.location.href)).toString();

        fetch(adresTokenu, {
            credentials: "same-origin",
            cache: "no-store",
            headers: {"Accept": "application/json"}
        }).then(function (odpowiedz) {
            if (!odpowiedz.ok) {
                throw new Error("HTTP " + odpowiedz.status);
            }
            return odpowiedz.json();
        }).then(function (dane) {
            ustawToken(form, dane.token);
            wyslijPonownie(form, przycisk);
        }).catch(function (blad) {
            if (window.console) {
                console.error("token-wyszukiwania:", blad);
            }
            window.alert(BLAD);
        });
    }, true);
})();
