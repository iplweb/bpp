// Punkt wejścia paczki dist/bledy-przegladarki.js (Grunt:
// esbuildBledyPrzegladarki), ładowanej przez templates/sentry.html.
import { captureEvent, init } from "@sentry/browser";

import { czyRobot, opcje } from "./bledy-przegladarki.js";
import { raportOZasobach, zdarzenieRaportu } from "./nieudane-zasoby.js";
import "./obslugiwana-przegladarka.js";

const element = document.getElementById("bpp-bledy-przegladarki");
// Robotom (Baiduspider-render, Bytespider…) nie startujemy SDK wcale — ich
// błędy to szum, patrz czyRobot w filtry-bledow.js. Tak samo przeglądarkom
// bez funkcji, których używają skrypty BPP (obslugiwana-przegladarka.js).
if (
    element &&
    !czyRobot(window.navigator.userAgent) &&
    window.bppPrzegladarka.obslugiwana
) {
    init(opcje(JSON.parse(element.textContent)));
    const raport = raportOZasobach(window);
    if (raport) {
        // captureEvent, nie captureMessage — patrz zdarzenieRaportu.
        captureEvent(zdarzenieRaportu(raport));
    }
}
