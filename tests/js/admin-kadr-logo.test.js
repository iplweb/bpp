// @vitest-environment jsdom
//
// Kadr logo uczelni na pasku menu (FD#746): zapis kadru, suwaki, obcinanie
// marginesów i usuwanie białego tła.
import { describe, expect, it } from "vitest";

import {
    czyCaly,
    marginesy,
    MIN_BOK,
    naSuwaki,
    odczytajKadr,
    usunBialeTlo,
    zapiszKadr,
    zPrzeciagniecia,
    zSuwakow,
} from "../../src/bpp/static/bpp/js/admin-kadr-logo.js";

// Obrazek szer×wys RGBA: białe tło, czerwony prostokąt [x1,x2)×[y1,y2).
function obrazek(szer, wys, [x1, y1, x2, y2], tlo = [255, 255, 255, 255]) {
    const dane = new Uint8ClampedArray(szer * wys * 4);
    for (let y = 0; y < wys; y++) {
        for (let x = 0; x < szer; x++) {
            const i = (y * szer + x) * 4;
            const w = x >= x1 && x < x2 && y >= y1 && y < y2 ? [200, 0, 0, 255] : tlo;
            dane.set(w, i);
        }
    }
    return dane;
}

describe("kadr", () => {
    it("całe logo zapisuje się jako puste pole", () => {
        expect(zapiszKadr({ x: 0, y: 0, szer: 1, wys: 1 })).toBe("");
        expect(czyCaly(odczytajKadr(""))).toBe(true);
        expect(czyCaly(odczytajKadr("śmieci"))).toBe(true);
    });

    it("zapis i odczyt", () => {
        const kadr = odczytajKadr("0.1,0.2,0.5,0.25");
        expect(kadr).toEqual({ x: 0.1, y: 0.2, szer: 0.5, wys: 0.25 });
        expect(zapiszKadr(kadr)).toBe("0.1,0.2,0.5,0.25");
    });

    it("kadr zawsze w obrazku", () => {
        expect(odczytajKadr("0.9,0,0.5,1").szer).toBeCloseTo(0.1);
    });

    it("suwaki ↔ kadr", () => {
        const kadr = zSuwakow({ lewo: 10, prawo: 20, gora: 0, dol: 50 });
        expect(kadr.x).toBeCloseTo(0.1);
        expect(kadr.szer).toBeCloseTo(0.7);
        expect(kadr.wys).toBeCloseTo(0.5);
        const s = naSuwaki(kadr);
        expect(s.prawo).toBeCloseTo(20);
        expect(s.dol).toBeCloseTo(50);
    });

    it("suwaki nachodzące na siebie zostawiają najmniejszy kadr", () => {
        const kadr = zSuwakow({ lewo: 95, prawo: 95, gora: 0, dol: 0 });
        expect(kadr.szer).toBeCloseTo(MIN_BOK);
    });

    it("przeciągnięcie w dowolną stronę", () => {
        expect(zPrzeciagniecia([0.8, 0.9], [0.2, 0.1])).toEqual({
            x: 0.2,
            y: 0.1,
            szer: expect.closeTo(0.6),
            wys: expect.closeTo(0.8),
        });
    });
});

describe("obraz", () => {
    it("obcina puste marginesy (białe tło)", () => {
        const kadr = marginesy(obrazek(10, 10, [2, 3, 6, 8]), 10, 10);
        expect(kadr).toEqual({
            x: 0.2,
            y: 0.3,
            szer: expect.closeTo(0.4),
            wys: expect.closeTo(0.5),
        });
    });

    it("obcina puste marginesy (przezroczyste tło)", () => {
        const kadr = marginesy(obrazek(10, 10, [0, 0, 5, 10], [0, 0, 0, 0]), 10, 10);
        expect(kadr.szer).toBeCloseTo(0.5);
    });

    it("usuwa białe tło połączone z krawędzią, biel w środku zostaje", () => {
        // Czerwona ramka z białym środkiem.
        const dane = obrazek(9, 9, [1, 1, 8, 8]);
        dane.set([255, 255, 255, 255], (4 * 9 + 4) * 4);
        usunBialeTlo(dane, 9, 9);
        expect(dane[3]).toBe(0); // róg: tło
        expect(dane[(4 * 9 + 4) * 4 + 3]).toBe(255); // środek: zostaje
        expect(dane[(1 * 9 + 1) * 4 + 3]).toBe(255); // ramka
    });
});
