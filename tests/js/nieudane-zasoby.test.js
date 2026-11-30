// @vitest-environment jsdom
import { describe, expect, test } from "vitest";
import { raportOZasobach } from "../../src/bpp/static/bpp/js/nieudane-zasoby.js";

const O = "https://bpp.example.com";
const PACZKA = `${O}/static/CACHE/js/output.abc.js`;

function okno({ nieudane, jQuery = true, skrypty = [PACZKA], wpisy = [] }) {
    return {
        location: { origin: O },
        jQuery: jQuery ? () => {} : undefined,
        bppNieudaneZasoby: nieudane,
        document: { scripts: skrypty.map((src) => ({ src })) },
        performance: { getEntriesByName: (u) => wpisy.filter((w) => w.name === u) },
    };
}

describe("raport o niewczytanych zasobach", () => {
    test("wszystko działa → brak raportu", () => {
        expect(raportOZasobach(okno({ nieudane: [] }))).toBeNull();
    });

    test("strona bez wczesnego skryptu (admin) → brak jQuery nic nie znaczy", () => {
        expect(raportOZasobach(okno({ jQuery: false }))).toBeNull();
    });

    test("obcy skrypt (UserWay) → brak raportu", () => {
        const nieudane = [{ url: "https://cdn.userway.org/w.js", opis: "nie pobrano" }];
        expect(raportOZasobach(okno({ nieudane }))).toBeNull();
    });

    test("404 paczki → adres, status i rozmiar", () => {
        const r = raportOZasobach(
            okno({
                nieudane: [{ url: PACZKA, opis: "nie pobrano" }],
                jQuery: false,
                wpisy: [{ name: PACZKA, responseStatus: 404, decodedBodySize: 9, duration: 12.4 }],
            }),
        );
        expect(r.message).toContain("brak jQuery");
        expect(r.extra.nieudane).toEqual([
            { url: PACZKA, opis: "nie pobrano", status_http: 404, bajtow: 9, czas_ms: 12 },
        ]);
    });

    test("ucięta paczka bez zdarzenia błędu → raport z rozmiarem skryptów", () => {
        const r = raportOZasobach(
            okno({ nieudane: [], jQuery: false, wpisy: [{ name: PACZKA, decodedBodySize: 100, duration: 1 }] }),
        );
        expect(r.extra.skrypty[0]).toMatchObject({ url: PACZKA, bajtow: 100 });
    });

    test("nieudany inny nasz skrypt przy działającym jQuery", () => {
        const r = raportOZasobach(okno({ nieudane: [{ url: `${O}/static/x.js`, opis: "nie pobrano" }] }));
        expect(r.message).toBe("Nie wczytano zasobu strony");
    });
});
