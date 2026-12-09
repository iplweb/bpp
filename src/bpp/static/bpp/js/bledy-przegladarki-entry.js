// Punkt wejścia paczki dist/bledy-przegladarki.js (Grunt:
// esbuildBledyPrzegladarki), ładowanej przez templates/sentry.html.
import { captureMessage, init } from "@sentry/browser";

import { czyRobot, opcje } from "./bledy-przegladarki.js";
import { raportOZasobach } from "./nieudane-zasoby.js";

const element = document.getElementById("bpp-bledy-przegladarki");
// Robotom (Baiduspider-render, Bytespider…) nie startujemy SDK wcale — ich
// błędy to szum, patrz czyRobot w filtry-bledow.js.
if (element && !czyRobot(window.navigator.userAgent)) {
    init(opcje(JSON.parse(element.textContent)));
    const raport = raportOZasobach(window);
    if (raport) {
        captureMessage(raport.message, { level: "error", extra: raport.extra });
    }
}
