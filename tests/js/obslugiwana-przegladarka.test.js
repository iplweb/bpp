// @vitest-environment jsdom
//
// Rozpoznawanie zbyt starej przeglądarki (BPP-FRONTEND-5H/5I/5J): komunikat
// dla człowieka i brak startu SDK błędów.
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

const SCIEZKA = "../../src/bpp/static/bpp/js/obslugiwana-przegladarka.js";

async function zaladuj() {
    vi.resetModules();
    delete window.bppPrzegladarka;
    await import(SCIEZKA);
    return window.bppPrzegladarka;
}

beforeEach(() => {
    document.body.innerHTML = "<main>treść</main>";
    document.documentElement.lang = "pl";
});

afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
});

describe("aktualna przeglądarka", () => {
    test("obsługiwana, bez komunikatu", async () => {
        const p = await zaladuj();
        expect(p.obslugiwana).toBe(true);
        expect(p.brakuje).toEqual([]);
        expect(document.getElementById("bpp-stara-przegladarka")).toBeNull();
    });
});

describe("stara przeglądarka", () => {
    const oryginal = Element.prototype.replaceChildren;
    afterEach(() => {
        Element.prototype.replaceChildren = oryginal;
    });

    test.each(["Element.replaceChildren", "queueMicrotask"])(
        "brak %s → nieobsługiwana i komunikat",
        async (nazwa) => {
            if (nazwa === "queueMicrotask") {
                vi.stubGlobal("queueMicrotask", undefined);
            } else {
                delete Element.prototype.replaceChildren;
            }
            await sprawdzStara(nazwa);
        },
    );

    async function sprawdzStara(nazwa) {
        const p = await zaladuj();
        expect(p.obslugiwana).toBe(false);
        expect(p.brakuje).toContain(nazwa);
        const komunikat = document.getElementById("bpp-stara-przegladarka");
        expect(komunikat.getAttribute("role")).toBe("alert");
        expect(komunikat.textContent).toMatch(/zbyt stara/);
        expect(document.body.firstChild).toBe(komunikat);
    }

    test("komunikat po angielsku na stronie en, tylko raz", async () => {
        document.documentElement.lang = "en";
        const p = await zaladuj();
        const okno = { Element: function () {}, queueMicrotask: () => {} };
        expect(p.brakujaceFunkcje(okno)).toEqual([
            "Element.replaceChildren",
            "Element.toggleAttribute",
        ]);
        p.pokazKomunikat(document);
        p.pokazKomunikat(document);
        const wszystkie = document.querySelectorAll("#bpp-stara-przegladarka");
        expect(wszystkie).toHaveLength(1);
        expect(wszystkie[0].textContent).toMatch(/too old/);
    });
});
