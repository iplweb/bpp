// Punkt wejścia paczki dist/bledy-przegladarki.js (Grunt:
// esbuildBledyPrzegladarki), ładowanej przez templates/sentry.html.
import { captureMessage, init } from "@sentry/browser";

import { opcje } from "./bledy-przegladarki.js";
import { raportOZasobach } from "./nieudane-zasoby.js";

const element = document.getElementById("bpp-bledy-przegladarki");
if (element) {
    init(opcje(JSON.parse(element.textContent)));
    const raport = raportOZasobach(window);
    if (raport) {
        captureMessage(raport.message, { level: "error", extra: raport.extra });
    }
}
