// @vitest-environment jsdom
//
// Filtr błędów z przeglądarki (Rollbar `checkIgnore`, Sentry `beforeSend`): odsiewa zgłoszenia, na
// których nie da się nic zrobić — błędy z obcych skryptów (widget dostępności
// UserWay na CDN) oraz zdarzenia bez użytecznego stack trace'u.
//
// filtry-bledow.js jest ZWYKŁYM skryptem (nie modułem), bo rollbar.html
// ładuje go wcześnie w <head> — `type="module"` odroczyłoby wykonanie i część
// błędów z czasu ładowania strony uciekłaby przed inicjalizacją. Dlatego
// ładujemy go tu dla efektu ubocznego i czytamy z `window`, tak samo jak
// robi to djangoql-locate.test.js.
import { describe, test, expect, beforeAll } from "vitest";

let czyPominac, czyPominacSentry;

beforeAll(async () => {
    await import("../../src/bpp/static/bpp/js/filtry-bledow.js");
    ({ czyPominac, czyPominacSentry } = window.bppFiltryBledow);
});

const ORIGIN = "https://bpp.piwet.pulawy.pl";

function payloadZRamkami(filenames, exception) {
    return {
        body: {
            trace: {
                exception: exception || { class: "TypeError", message: "x" },
                frames: filenames.map((f) => ({ filename: f })),
            },
        },
    };
}

describe("błędy z naszego kodu — raportujemy", () => {
    test("ramka z naszego origin", () => {
        const p = payloadZRamkami([`${ORIGIN}/static/bpp/js/core.js`]);
        expect(czyPominac(p, ORIGIN)).toBe(false);
    });

    test("ścieżka względna też jest nasza", () => {
        expect(czyPominac(payloadZRamkami(["/static/bpp/js/core.js"]), ORIGIN)).toBe(
            false,
        );
    });

    test("mieszanka: nasza ramka w stosie obok obcej", () => {
        const p = payloadZRamkami([
            "https://cdn.userway.org/widgetapp/widget.js",
            `${ORIGIN}/static/bpp/js/core.js`,
        ]);
        expect(czyPominac(p, ORIGIN)).toBe(false);
    });
});

describe("obce skrypty — pomijamy", () => {
    test("widget UserWay (Rollbar #1477: lookbehind w starym Safari)", () => {
        const p = payloadZRamkami(
            ["https://cdn.userway.org/widgetapp/2026-07-07/widget_app_base.js"],
            {
                class: "SyntaxError",
                message: "invalid group specifier name",
            },
        );
        expect(czyPominac(p, ORIGIN)).toBe(true);
    });

    test("dowolny inny obcy host", () => {
        const p = payloadZRamkami(["https://example.com/tracker.js"]);
        expect(czyPominac(p, ORIGIN)).toBe(true);
    });
});

describe("zgłoszenia bez lokalizacji I bez treści — pomijamy", () => {
    test("Rollbar #444: błąd ładowania <link>, class '(unknown)', message '{}'", () => {
        const p = {
            body: { trace: { exception: { class: "(unknown)", message: "{}" }, frames: [] } },
        };
        expect(czyPominac(p, ORIGIN)).toBe(true);
    });

    test("filename '(unknown)' przy pustym opisie też pomijamy", () => {
        const p = payloadZRamkami(["(unknown)"], { class: "(unknown)", message: "" });
        expect(czyPominac(p, ORIGIN)).toBe(true);
    });

    test("ALE filename '(unknown)' z konkretnym wyjątkiem → raportuj", () => {
        // Brak lokalizacji nie znaczy brak informacji: klasa i komunikat
        // wystarczą, żeby zacząć szukać. Za szeroka reguła zjadałaby nasze
        // błędy — patrz sekcja niżej.
        const p = payloadZRamkami(["(unknown)"], {
            class: "TypeError",
            message: "x is not a function",
        });
        expect(czyPominac(p, ORIGIN)).toBe(false);
    });
});

describe("bezpieczeństwo filtra — w razie wątpliwości raportuj", () => {
    test("payload bez body nie wywala filtra i NIE wycisza", () => {
        expect(czyPominac({}, ORIGIN)).toBe(false);
        expect(czyPominac(null, ORIGIN)).toBe(false);
        expect(czyPominac(undefined, ORIGIN)).toBe(false);
    });

    test("trace_chain (wyjątki łańcuchowe) jest obsługiwany", () => {
        const p = {
            body: {
                trace_chain: [
                    { frames: [{ filename: `${ORIGIN}/static/a.js` }] },
                    { frames: [{ filename: "https://cdn.userway.org/w.js" }] },
                ],
            },
        };
        expect(czyPominac(p, ORIGIN)).toBe(false);
    });

    test("trace_chain wyłącznie z obcych skryptów jest pomijany", () => {
        const p = {
            body: {
                trace_chain: [{ frames: [{ filename: "https://cdn.userway.org/w.js" }] }],
            },
        };
        expect(czyPominac(p, ORIGIN)).toBe(true);
    });
});

// Kształty payloadów zmierzone na rollbar.js 3.1.0 (nie wymyślone):
// ręczny log daje `body.message` BEZ `trace`/`frames`, a odrzucona obietnica
// z reason innym niż Error daje ramkę z filename "(unknown)".
describe("nasze błędy, które wcześniej filtr zjadał", () => {
    test("ręczny Rollbar.error('...') — body.message, zero ramek", () => {
        const p = { body: { message: { body: "coś poszło nie tak" }, telemetry: [] } };
        expect(czyPominac(p, ORIGIN)).toBe(false);
    });

    test("ostrzeżenie samego Rollbara o rate-limicie (też body.message)", () => {
        const p = {
            body: { message: { body: "maxItems has been hit. Ignoring errors..." } },
        };
        expect(czyPominac(p, ORIGIN)).toBe(false);
    });

    test("odrzucona obietnica z reason innym niż Error", () => {
        const p = {
            body: {
                trace: {
                    exception: { class: "UnhandledRejection", message: "{...}" },
                    frames: [{ filename: "(unknown)" }],
                },
            },
        };
        expect(czyPominac(p, ORIGIN)).toBe(false);
    });

    test("SyntaxError bez ścieżki NIE jest wyciszany — to może być nasz bundle", () => {
        // Rollbar #502. Przeglądarka ujawnia treść błędu parsowania tylko dla
        // skryptów same-origin (obce bez CORS dają "Script error."), więc
        // konkretny komunikat sugeruje, że któryś NASZ statyk się nie parsuje.
        const p = payloadZRamkami(["SyntaxError: Unexpected token ="], {
            class: "SyntaxError",
            message: "Unexpected token =",
        });
        expect(czyPominac(p, ORIGIN)).toBe(false);
    });

    test("ale SyntaxError z obcego skryptu nadal wyciszamy (#1477)", () => {
        const p = payloadZRamkami(["https://cdn.userway.org/widgetapp/w.js"], {
            class: "SyntaxError",
            message: "invalid group specifier name",
        });
        expect(czyPominac(p, ORIGIN)).toBe(true);
    });
});

describe("odporność filtra", () => {
    test("brak origin (stara przeglądarka bez location.origin) → raportuj", () => {
        expect(czyPominac(payloadZRamkami(["https://cdn.userway.org/w.js"]), undefined)).toBe(
            false,
        );
    });

    test("host podszywający się pod nasz nie uchodzi za nasz", () => {
        const p = payloadZRamkami([`${ORIGIN}.evil.example/x.js`]);
        expect(czyPominac(p, ORIGIN)).toBe(true);
    });
});

describe("ta sama reguła dla zdarzeń Sentry/GlitchTip", () => {
    const HREF = `${ORIGIN}/bpp/szukaj/?q=x`;

    function zdarzenie(frames, exc = { type: "TypeError", value: "x" }) {
        return { exception: { values: [{ ...exc, stacktrace: { frames } }] } };
    }

    test("nasza ramka (także obok obcej) → raportuj", () => {
        const e = zdarzenie([
            { filename: "https://cdn.userway.org/w.js", lineno: 1 },
            { filename: `${ORIGIN}/static/bpp/js/core.js`, lineno: 5 },
        ]);
        expect(czyPominacSentry(e, ORIGIN, HREF)).toBe(false);
    });

    test("wyłącznie obcy skrypt → pomiń", () => {
        const e = zdarzenie([{ filename: "https://cdn.userway.org/w.js", lineno: 1 }]);
        expect(czyPominacSentry(e, ORIGIN, HREF)).toBe(true);
    });

    test("gołe zdarzenie z ramką zastępczą SDK → pomiń", () => {
        const e = zdarzenie([{ filename: HREF }], {
            type: "Event",
            value: "Event `Event` (type=error) captured as exception",
        });
        expect(czyPominacSentry(e, ORIGIN, HREF)).toBe(true);
    });

    const ODRZUCENIE = {
        type: "auto.browser.global_handlers.onunhandledrejection",
        handled: false,
        synthetic: true,
    };

    test.each([
        "[object XMLHttpRequest]",
        "[object HTMLLinkElement]",
        "[object HTMLScriptElement]",
    ])("obietnica odrzucona gołym obiektem %s (UserWay) → pomiń", (value) => {
        const e = { exception: { values: [{ type: "Error", value, mechanism: ODRZUCENIE }] } };
        expect(czyPominacSentry(e, ORIGIN, HREF)).toBe(true);
    });

    test.each([
        "NetworkError when attempting to fetch resource. (api.userway.org)",
        "Failed to fetch (api.userway.org)",
        "Load failed (cdn.userway.org)",
    ])("nieudane żądanie widgetu: %s → pomiń", (value) => {
        const e = { exception: { values: [{ type: "TypeError", value, mechanism: ODRZUCENIE }] } };
        expect(czyPominacSentry(e, ORIGIN, HREF)).toBe(true);
    });

    test.each([
        "Failed to fetch",
        "Failed to fetch (bpp.piwet.pulawy.pl)",
        "Failed to fetch (userway.org.example.com)",
        "Failed to fetch (zluserway.org)",
    ])("nieudane żądanie nie do UserWay: %s → raportuj", (value) => {
        const e = { exception: { values: [{ type: "TypeError", value, mechanism: ODRZUCENIE }] } };
        expect(czyPominacSentry(e, ORIGIN, HREF)).toBe(false);
    });

    test("odrzucona obietnica z treścią → raportuj", () => {
        for (const value of ["Błąd zapisu", "[object Object]", "x [object XMLHttpRequest]"]) {
            const e = { exception: { values: [{ type: "Error", value, mechanism: ODRZUCENIE }] } };
            expect(czyPominacSentry(e, ORIGIN, HREF)).toBe(false);
        }
    });

    test("goły obiekt, ale z naszą ramką albo nie z odrzuconej obietnicy → raportuj", () => {
        const value = "[object XMLHttpRequest]";
        const nasza = zdarzenie([{ filename: "/static/bpp/js/core.js", lineno: 3 }], {
            type: "Error", value, mechanism: ODRZUCENIE,
        });
        expect(czyPominacSentry(nasza, ORIGIN, HREF)).toBe(false);
        const inny = { exception: { values: [{ type: "Error", value, mechanism: { type: "generic" } }] } };
        expect(czyPominacSentry(inny, ORIGIN, HREF)).toBe(false);
    });

    test("konkretny wyjątek bez lokalizacji → raportuj", () => {
        const e = zdarzenie([{ filename: HREF }], {
            type: "SyntaxError",
            value: "Unexpected token =",
        });
        expect(czyPominacSentry(e, ORIGIN, HREF)).toBe(false);
    });

    test("błąd skryptu inline (adres strony, ale z numerem linii) → raportuj", () => {
        const e = zdarzenie([{ filename: HREF, lineno: 12 }]);
        expect(czyPominacSentry(e, ORIGIN, HREF)).toBe(false);
    });

    test("captureMessage i nieznany kształt → raportuj", () => {
        expect(czyPominacSentry({ message: "coś" }, ORIGIN, HREF)).toBe(false);
        expect(czyPominacSentry({}, ORIGIN, HREF)).toBe(false);
        expect(czyPominacSentry(null, ORIGIN, HREF)).toBe(false);
        expect(czyPominacSentry(zdarzenie([]), undefined, HREF)).toBe(false);
    });

    test("mieszany łańcuch wyjątków: choć jedna nasza ramka → raportuj", () => {
        const e = {
            exception: {
                values: [
                    { type: "A", stacktrace: { frames: [{ filename: "https://x.example/a.js" }] } },
                    { type: "B", stacktrace: { frames: [{ filename: "/static/a.js" }] } },
                ],
            },
        };
        expect(czyPominacSentry(e, ORIGIN, HREF)).toBe(false);
    });
});
