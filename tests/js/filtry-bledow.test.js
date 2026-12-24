// @vitest-environment jsdom
//
// Filtr błędów z przeglądarki (Rollbar `checkIgnore`, Sentry `beforeSend`): odsiewa zgłoszenia, na
// których nie da się nic zrobić — błędy z obcych skryptów (rozszerzenia,
// cudze CDN-y) oraz zdarzenia bez użytecznego stack trace'u.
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
            "https://cdn.example.net/widgetapp/widget.js",
            `${ORIGIN}/static/bpp/js/core.js`,
        ]);
        expect(czyPominac(p, ORIGIN)).toBe(false);
    });
});

describe("obce skrypty — pomijamy", () => {
    test("cudzy bundle z lookbehind w starym Safari (Rollbar #1477)", () => {
        const p = payloadZRamkami(
            ["https://cdn.example.net/widgetapp/2026-07-07/widget_app_base.js"],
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
                    { frames: [{ filename: "https://cdn.example.net/w.js" }] },
                ],
            },
        };
        expect(czyPominac(p, ORIGIN)).toBe(false);
    });

    test("trace_chain wyłącznie z obcych skryptów jest pomijany", () => {
        const p = {
            body: {
                trace_chain: [{ frames: [{ filename: "https://cdn.example.net/w.js" }] }],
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
        const p = payloadZRamkami(["https://cdn.example.net/widgetapp/w.js"], {
            class: "SyntaxError",
            message: "invalid group specifier name",
        });
        expect(czyPominac(p, ORIGIN)).toBe(true);
    });
});

describe("odporność filtra", () => {
    test("brak origin (stara przeglądarka bez location.origin) → raportuj", () => {
        expect(czyPominac(payloadZRamkami(["https://cdn.example.net/w.js"]), undefined)).toBe(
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
            { filename: "https://cdn.example.net/w.js", lineno: 1 },
            { filename: `${ORIGIN}/static/bpp/js/core.js`, lineno: 5 },
        ]);
        expect(czyPominacSentry(e, ORIGIN, HREF)).toBe(false);
    });

    test("wyłącznie obcy skrypt → pomiń", () => {
        const e = zdarzenie([{ filename: "https://cdn.example.net/w.js", lineno: 1 }]);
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
        "[object HTMLScriptElement]",
        "Failed to fetch (api.userway.org)",
        "Failed to fetch",
    ])("odrzucona obietnica %s (dawne wyjątki pod UserWay) → raportuj", (value) => {
        const e = { exception: { values: [{ type: "Error", value, mechanism: ODRZUCENIE }] } };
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

    // BPP-FRONTEND-2E i -5L: Chrome na iOS wstrzykuje w stronę skrypt Tłumacza
    // Google, a jego rekurencja wygląda jak błąd skryptu inline.
    describe("rekurencja w skrypcie wstrzykniętym przez Chrome na iOS", () => {
        const CHROME_IOS =
            "Mozilla/5.0 (iPhone; CPU iPhone OS 26_6 like Mac OS X) " +
            "AppleWebKit/605.1.15 (KHTML, like Gecko) " +
            "CriOS/159.0.8154.57 Mobile/15E148 Safari/604.1";
        const SAFARI =
            "Mozilla/5.0 (iPhone; CPU iPhone OS 26_6 like Mac OS X) " +
            "AppleWebKit/605.1.15 (KHTML, like Gecko) " +
            "Version/26.6 Mobile/15E148 Safari/604.1";
        const REKURENCJA = {
            type: "RangeError",
            value: "Maximum call stack size exceeded.",
        };
        const ramki = (adres) => [
            { filename: adres, function: "Ck", lineno: 236, colno: 403 },
            { filename: adres, function: "Ak", lineno: 236, colno: 70 },
        ];

        test("wszystkie ramki w dokumencie strony → pomiń", () => {
            const e = zdarzenie(ramki(HREF), REKURENCJA);
            expect(czyPominacSentry(e, ORIGIN, HREF, CHROME_IOS)).toBe(true);
            expect(czyPominacSentry(e, ORIGIN, `${HREF}#opis`, CHROME_IOS)).toBe(true);
        });

        test("ramka z naszego pliku → raportuj", () => {
            const e = zdarzenie(
                [...ramki(HREF), { filename: `${ORIGIN}/static/a.js`, lineno: 3 }],
                REKURENCJA,
            );
            expect(czyPominacSentry(e, ORIGIN, HREF, CHROME_IOS)).toBe(false);
        });

        test("inna przeglądarka, brak UA albo inny błąd → raportuj", () => {
            const e = zdarzenie(ramki(HREF), REKURENCJA);
            expect(czyPominacSentry(e, ORIGIN, HREF, SAFARI)).toBe(false);
            expect(czyPominacSentry(e, ORIGIN, HREF)).toBe(false);
            const inny = zdarzenie(ramki(HREF));
            expect(czyPominacSentry(inny, ORIGIN, HREF, CHROME_IOS)).toBe(false);
        });

        test("panel /admin/ ma jeszcze własne skrypty inline → raportuj", () => {
            const admin = `${ORIGIN}/admin/bpp/autor/`;
            const e = zdarzenie(ramki(admin), REKURENCJA);
            expect(czyPominacSentry(e, ORIGIN, admin, CHROME_IOS)).toBe(false);
        });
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

describe("roboty — SDK nie startuje", () => {
    const ROBOTY = [
        "Mozilla/5.0 (compatible; Baiduspider-render/2.0; +http://www.baidu.com/search/spider.html)",
        "Mozilla/5.0 (Linux; Android 5.0) AppleWebKit/537.36 (KHTML, like Gecko) Mobile Safari/537.36 (compatible; Bytespider; spider-feedback@bytedance.com)",
        "meta-webindexer/1.1 (+https://developers.facebook.com/docs/sharing/webmasters/crawler)",
        "meta-externalagent/1.1 (+https://developers.facebook.com/docs/sharing/webmasters/crawler)",
        "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; Googlebot/2.1; +http://www.google.com/bot.html) Chrome/120.0 Safari/537.36",
        "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)",
        "Mozilla/5.0 (compatible; YandexBot/3.0; +http://yandex.com/bots)",
        "Mozilla/5.0 (compatible; AhrefsBot/7.0; +http://ahrefs.com/robot/)",
        "Mozilla/5.0 (compatible; SemrushBot/7~bl; +http://www.semrush.com/bot.html)",
        "Mozilla/5.0 (Linux; Android 7.0;) AppleWebKit/537.36 (KHTML, like Gecko) Mobile Safari/537.36 (compatible; PetalBot;+https://webmaster.petalsearch.com/site/petalbot)",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_5) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/13.1.1 Safari/605.1.15 (Applebot/0.1)",
        "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; GPTBot/1.2; +https://openai.com/gptbot)",
        "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; ClaudeBot/1.0; +claudebot@anthropic.com)",
        "CCBot/2.0 (https://commoncrawl.org/faq/)",
        "Mozilla/5.0 (compatible; DotBot/1.2; +https://opensiteexplorer.org/dotbot)",
        "Mozilla/5.0 (compatible; MJ12bot/v1.4.8; http://mj12bot.com/)",
        "Mozilla/5.0 (compatible; NieznanyBot/1.0)",
        "Mozilla/5.0 (compatible; jakis-crawler 1.0)",
        // Podrobione UA telefonów (BPP-FRONTEND-38, bpp.umlub.pl).
        "Mozilla/5.0 (iPhone; CPU iPhone OS 18_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/151.0.0.0 Mobile/15E148 Safari/604.1",
        "Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0.0.0 Mobile Safari/537.36",
        "Mozilla/5.0 (Linux; Android 14; 23127PN0CC) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/147.0.0.0 Mobile Safari/537.36",
        "Mozilla/5.0 (Linux; Android 15; SM-S938B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/110.0.0.0 Mobile Safari/537.36",
    ];
    const LUDZIE = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15",
        "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0",
        "Mozilla/5.0 (Linux; Android 10; CUBOT X30) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36",
        // Prawdziwy Chrome na telefonach: obcięty UA Androida, pełny CriOS.
        "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Mobile Safari/537.36",
        "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36",
        "Mozilla/5.0 (iPhone; CPU iPhone OS 26_5_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/159.0.8154.57 Mobile/15E148 Safari/604.1",
        // Chrome 101–109: już .0.0.0, jeszcze z modelem telefonu.
        "Mozilla/5.0 (Linux; Android 12; Infinix X6817) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/105.0.0.0 Mobile Safari/537.36",
        // Przeglądarki na Chromium z własnym znacznikiem, WebView.
        "Mozilla/5.0 (Linux; Android 14; SM-S928B) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/27.0 Chrome/125.0.0.0 Mobile Safari/537.36",
        "Mozilla/5.0 (Linux; Android 14; SM-S928B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36 EdgA/131.0.0.0",
        "Mozilla/5.0 (Linux; Android 14; Pixel 8 Build/AP2A.240805.005; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/131.0.6778.39 Mobile Safari/537.36",
        // Playwright w testach integracyjnych — tam raport MA wyjść.
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/131.0.0.0 Safari/537.36",
        "",
        undefined,
    ];

    test.each(ROBOTY)("robot: %s", (ua) => {
        expect(window.bppFiltryBledow.czyRobot(ua)).toBe(true);
    });

    test.each(LUDZIE)("człowiek: %s", (ua) => {
        expect(window.bppFiltryBledow.czyRobot(ua)).toBe(false);
    });
});
