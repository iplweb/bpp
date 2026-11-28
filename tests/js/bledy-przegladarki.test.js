// @vitest-environment jsdom
//
// Prawdziwe SDK z atrapą transportu: sprawdzamy, co faktycznie wychodzi.
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import {
    BrowserClient,
    captureException,
    createTransport,
    getClient,
    init,
} from "@sentry/browser";
import { beforeSend, opcje } from "../../src/bpp/static/bpp/js/bledy-przegladarki.js";

const KONFIG = {
    dsn: "https://klucz@glitchtip.example.com/2",
    environment: "staging",
    release: "202611.1409",
    hostname: "bpp.example.com",
};
let wyslane;

function atrapaTransportu(options) {
    return createTransport(options, async ({ body }) => {
        wyslane.push(body);
        return { statusCode: 200 };
    });
}

beforeEach(() => {
    wyslane = [];
    window.history.pushState({}, "", "/szukaj/?q=Kowalski");
    document.cookie = "sessionid=ciasteczko-tajne";
    init({ ...opcje(KONFIG), transport: atrapaTransportu });
});

afterEach(async () => {
    await getClient().close();
    vi.restoreAllMocks();
});

describe("zdarzenie wysyłane przez SDK", () => {
    test("ma środowisko, wersję i tag instalacji, bez danych osobowych", async () => {
        expect(getClient()).toBeInstanceOf(BrowserClient);
        captureException(new TypeError("zły j@example.com"));
        await getClient().flush(2000);

        expect(wyslane).toHaveLength(1);
        const [, naglowek, tresc] = String(wyslane[0]).split("\n");
        expect(JSON.parse(naglowek).type).toBe("event");
        const event = JSON.parse(tresc);
        expect(event.environment).toBe("staging");
        expect(event.release).toBe("202611.1409");
        expect(event.tags.DJANGO_BPP_HOSTNAME).toBe("bpp.example.com");
        expect(event.sdk.settings.infer_ip).toBe("never");
        expect(event.request.url).toContain("/szukaj/");
        expect(String(wyslane[0])).not.toMatch(/Kowalski|j@example|ciasteczko/);
    });

    test("bez sesji, replay i śledzenia wydajności", () => {
        const o = getClient().getOptions();
        const nazwy = o.integrations.map((i) => i.name);
        for (const zle of ["Replay", "BrowserTracing", "BrowserSession", "Console"]) {
            expect(nazwy).not.toContain(zle);
        }
        expect(o.tracesSampleRate).toBeUndefined();
        expect(wyslane).toHaveLength(0);
    });
});

describe("beforeSend", () => {
    const obce = () => ({
        exception: {
            values: [
                { type: "E", value: "x", stacktrace: { frames: [{ filename: "https://cdn.userway.org/w.js" }] } },
            ],
        },
    });

    test("obcy skrypt odpada", () => {
        expect(beforeSend(obce())).toBeNull();
    });

    test("awaria filtra nie wycisza zgłoszenia", () => {
        vi.spyOn(console, "warn").mockImplementation(() => {});
        vi.spyOn(window.bppFiltryBledow, "czyPominacSentry").mockImplementation(() => {
            throw new Error("filtr");
        });
        expect(beforeSend(obce())).not.toBeNull();
        expect(console.warn).toHaveBeenCalled();
    });

    test("awaria czyszczenia wysyła okrojone, nie surowe", () => {
        vi.spyOn(console, "warn").mockImplementation(() => {});
        const e = { message: "j@example.com", exception: { values: [{ type: "E", value: "j@example.com" }] } };
        Object.defineProperty(e, "request", {
            enumerable: true,
            get() {
                throw new Error("czyszczenie");
            },
        });
        const wynik = beforeSend(e);
        expect(wynik.tags).toEqual({ bpp_pii: "blad" });
        expect(JSON.stringify(wynik)).not.toContain("j@example.com");
    });
});
