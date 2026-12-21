// Czy przeglądarka ma funkcje, z których korzystają skrypty BPP.
//
// Skrypty BPP wymagają przeglądarki z mniej więcej 2020 roku (Chrome/Edge 86,
// Firefox 78, Safari 14): `replaceChildren`, `toggleAttribute`,
// `queueMicrotask` (sprawdzamy te trzy; `replaceChildren` jest z nich
// najmłodsze, więc obejmuje też np. `ResizeObserver`). Na starszej część
// strony nie działa, a każdy błąd trafiał do GlitchTipa
// (BPP-FRONTEND-5H/5I/5J, grudzień 2026).
// W praktyce zgłaszały je roboty z podrobionym User-Agentem — UA mówi
// „Chrome 89/91” albo „HeadlessChrome 130”, a silnika brakuje funkcji, które
// Chrome ma od wersji 86 — ale ten sam objaw dałby prawdziwy stary telefon.
//
// Skutki, gdy przeglądarka jest za stara:
// - paczka błędów (bledy-przegladarki-entry.js) nie startuje SDK — nic nie
//   da się z tymi błędami zrobić, a zagłuszają prawdziwe;
// - na górze strony pojawia się komunikat dla człowieka.
//
// Celowo ES5 i zwykły skrypt (nie moduł): ma zadziałać właśnie w starej
// przeglądarce. Do paczki błędów wchodzi importem dla efektu ubocznego.
(function (root) {
    "use strict";

    function brakujaceFunkcje(okno) {
        var brakuje = [];
        var element = okno.Element && okno.Element.prototype;
        if (!element || typeof element.replaceChildren !== "function") {
            brakuje.push("Element.replaceChildren");
        }
        if (!element || typeof element.toggleAttribute !== "function") {
            brakuje.push("Element.toggleAttribute");
        }
        if (typeof okno.queueMicrotask !== "function") {
            brakuje.push("queueMicrotask");
        }
        return brakuje;
    }

    var TRESC = {
        pl:
            "Twoja przeglądarka jest zbyt stara i część funkcji tej strony " +
            "nie zadziała. Zaktualizuj ją albo użyj aktualnej wersji Chrome, " +
            "Edge, Firefoksa lub Safari.",
        en:
            "Your browser is too old and some features of this site will not " +
            "work. Please update it or use a current version of Chrome, Edge, " +
            "Firefox or Safari.",
    };

    function pokazKomunikat(dokument) {
        if (!dokument.body || dokument.getElementById("bpp-stara-przegladarka")) {
            return;
        }
        var jezyk = (dokument.documentElement.lang || "pl").slice(0, 2);
        var komunikat = dokument.createElement("div");
        komunikat.id = "bpp-stara-przegladarka";
        komunikat.className = "callout warning";
        komunikat.setAttribute("role", "alert");
        komunikat.style.margin = "0";
        komunikat.appendChild(dokument.createTextNode(TRESC[jezyk] || TRESC.pl));
        dokument.body.insertBefore(komunikat, dokument.body.firstChild);
    }

    var brakuje = brakujaceFunkcje(root);
    root.bppPrzegladarka = {
        obslugiwana: brakuje.length === 0,
        brakuje: brakuje,
        brakujaceFunkcje: brakujaceFunkcje,
        pokazKomunikat: pokazKomunikat,
    };

    if (brakuje.length && root.document) {
        if (root.document.readyState === "loading") {
            root.document.addEventListener("DOMContentLoaded", function () {
                pokazKomunikat(root.document);
            });
        } else {
            pokazKomunikat(root.document);
        }
    }
})(typeof window !== "undefined" ? window : this);
