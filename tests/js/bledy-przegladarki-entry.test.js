// @vitest-environment jsdom
//
// Punkt wejścia paczki bledy-przegladarki: robotom SDK nie startuje wcale,
// więc od nich nic nie wychodzi do GlitchTipa.
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

vi.mock("@sentry/browser", async (oryginal) => ({
    ...(await oryginal()),
    init: vi.fn(),
    captureMessage: vi.fn(),
}));

const KONFIG = { dsn: "https://klucz@glitchtip.example.com/2" };

async function uruchom(userAgent) {
    vi.spyOn(window.navigator, "userAgent", "get").mockReturnValue(userAgent);
    vi.resetModules();
    const sentry = await import("@sentry/browser");
    sentry.init.mockClear();
    sentry.captureMessage.mockClear();
    await import("../../src/bpp/static/bpp/js/bledy-przegladarki-entry.js");
    return sentry;
}

beforeEach(() => {
    document.body.innerHTML =
        '<script id="bpp-bledy-przegladarki" type="application/json">' +
        JSON.stringify(KONFIG) +
        "</script>";
    // Strona bez jQuery: dla człowieka to raport „Paczka skryptów…”.
    window.bppNieudaneZasoby = [];
});

afterEach(() => {
    vi.restoreAllMocks();
    delete window.bppNieudaneZasoby;
});

describe("start SDK", () => {
    test("robot (Baiduspider-render) — bez init i bez raportu", async () => {
        const sentry = await uruchom(
            "Mozilla/5.0 (compatible; Baiduspider-render/2.0; " +
                "+http://www.baidu.com/search/spider.html)",
        );
        expect(sentry.init).not.toHaveBeenCalled();
        expect(sentry.captureMessage).not.toHaveBeenCalled();
    });

    test("zwykła przeglądarka — init i raport o braku jQuery", async () => {
        const sentry = await uruchom(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 " +
                "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        );
        expect(sentry.init).toHaveBeenCalledTimes(1);
        expect(sentry.captureMessage).toHaveBeenCalledWith(
            "Paczka skryptów strony nie zadziałała (brak jQuery)",
            expect.anything(),
        );
    });
});
