// Punkt wejścia paczki dist/bledy-przegladarki.js (Grunt:
// esbuildBledyPrzegladarki), ładowanej przez templates/sentry.html.
import { init } from "@sentry/browser";

import { opcje } from "./bledy-przegladarki.js";

const element = document.getElementById("bpp-bledy-przegladarki");
if (element) {
    init(opcje(JSON.parse(element.textContent)));
}
