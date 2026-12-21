// @vitest-environment jsdom
//
// Podgląd grafiki w tle na makiecie strony (FD#746): styl warstwy jak
// w _app-konfig.scss, pomniejszony do szerokości makiety.
import { describe, expect, it } from "vitest";

import { POZYCJE, SZEROKOSC_STRONY, stylTla } from "../../src/bpp/static/bpp/js/admin-grafika-w-tle.js";

describe("stylTla", () => {
    it("róg, wielkość i widoczność z motywu, pomniejszone do makiety", () => {
        const s = stylTla({ pozycja: "lewy-gorny", rozmiar: "duzy", widocznosc: "60" }, SZEROKOSC_STRONY / 4);
        expect(s).toEqual({
            backgroundPosition: "left top",
            backgroundRepeat: "no-repeat",
            backgroundSize: "105px auto",
            opacity: "0.6",
        });
    });

    it("kafelki powtarzają grafikę, cały ekran ją rozciąga", () => {
        expect(stylTla({ pozycja: "kafelki", rozmiar: "maly", widocznosc: "12" }, 640).backgroundRepeat).toBe(
            "repeat",
        );
        const caly = stylTla({ pozycja: "caly", rozmiar: "maly", widocznosc: "100" }, 640);
        expect(caly.backgroundSize).toBe("cover");
        expect(caly.opacity).toBe("1");
    });

    it("bez ustawień — domyślne konfiguratora (prawy dolny róg, średni, słaba)", () => {
        const s = stylTla({}, SZEROKOSC_STRONY);
        expect(s.backgroundPosition).toBe(POZYCJE["prawy-dolny"]);
        expect(s.backgroundSize).toBe("240px auto");
        expect(s.opacity).toBe("0.3");
    });
});
