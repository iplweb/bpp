// @vitest-environment jsdom
//
// Kadr zdjęcia autora: geometria (kadr zawsze w granicach zdjęcia).
import { describe, expect, it } from "vitest";

import {
    bokZeSuwaka,
    dosun,
    inicjujKadrowanie,
    kadrCentralny,
    obroc,
    odczytajKadr,
    PROPORCJE,
    suwakZBoku,
    wymiaryPoObrocie,
    zakresBoku,
    zapiszKadr,
    zmienBok,
    zmienProporcje,
} from "../../src/bpp/static/bpp/js/kadrowanie-zdjecia.js";

const W = 1000;
const H = 600;

describe("kadrowanie-zdjecia", () => {
    it("kadr początkowy = centralny kwadrat", () => {
        expect(kadrCentralny(W, H)).toEqual({
            x: 200,
            y: 0,
            bok: 600,
            obrot: 0,
            proporcja: 1,
        });
    });

    it("suwak: 0 = cały krótszy bok, 100 = najmniejszy kadr", () => {
        const zakres = zakresBoku(W, H);
        expect(bokZeSuwaka(0, zakres)).toBe(600);
        expect(bokZeSuwaka(100, zakres)).toBeCloseTo(200);
    });

    it("małe zdjęcie: kadr nie może przekroczyć zdjęcia", () => {
        expect(zakresBoku(150, 120)).toEqual({ min: 120, max: 120 });
    });

    it("dosuwa kadr do krawędzi", () => {
        const kadr = { x: 900, y: -20, bok: 300, obrot: 0 };
        expect(dosun(kadr, W, H)).toEqual({
            x: 700,
            y: 0,
            bok: 300,
            obrot: 0,
            proporcja: 1,
        });
    });

    it("powiększanie trzyma środek", () => {
        expect(zmienBok(kadrCentralny(W, H), 300, W, H)).toEqual({
            x: 350,
            y: 150,
            bok: 300,
            obrot: 0,
            proporcja: 1,
        });
    });

    it("cztery obroty wracają do punktu wyjścia i mieszczą się w zdjęciu", () => {
        const start = { x: 10, y: 250, bok: 300, obrot: 0, proporcja: 1 };
        let kadr = start;
        for (let i = 0; i < 4; i += 1) {
            kadr = obroc(kadr, W, H);
            expect(dosun(kadr, W, H)).toEqual(kadr);
        }
        expect(kadr).toEqual(start);
    });

    it("obrót o 90° zamienia wymiary", () => {
        expect(wymiaryPoObrocie(W, H, 90)).toEqual([H, W]);
        expect(wymiaryPoObrocie(W, H, 180)).toEqual([W, H]);
    });

    it("zapis: liczby całkowite w granicach zdjęcia", () => {
        const kadr = { x: 400.6, y: 0.2, bok: 599.6, obrot: 0 };
        expect(zapiszKadr(kadr, W, H)).toBe("400,0,600,0");
    });

    it("odczyt zapisanego kadru; pusty i błędny → centralny", () => {
        expect(odczytajKadr("10,20,300,90", W, H)).toEqual({
            x: 10,
            y: 20,
            bok: 300,
            obrot: 90,
            proporcja: 1,
        });
        for (const zly of [
            "",
            undefined,
            "a,b,c,d",
            "1,2,0,0",
            "1,2,3,45",
            "1,2,3,4,5,0",
        ]) {
            expect(odczytajKadr(zly, W, H)).toEqual(kadrCentralny(W, H));
        }
    });

    it("portret 3:4: centralny, mieści się w zdjęciu", () => {
        const P = PROPORCJE.portret;
        // Zdjęcie poziome: wysokość ogranicza kadr (600 → szerokość 450).
        expect(kadrCentralny(W, H, 0, P)).toEqual({
            x: 275,
            y: 0,
            bok: 450,
            obrot: 0,
            proporcja: P,
        });
        expect(zakresBoku(W, H, P).max).toBe(450);
        // Zdjęcie pionowe: szerokość ogranicza kadr.
        expect(kadrCentralny(600, 1000, 0, P)).toMatchObject({
            x: 0,
            y: 100,
            bok: 600,
        });
    });

    it("zapis portretu: pięć liczb, kwadratu: cztery (jak dawniej)", () => {
        const P = PROPORCJE.portret;
        expect(zapiszKadr(kadrCentralny(W, H, 0, P), W, H)).toBe("275,0,450,600,0");
        expect(zapiszKadr(kadrCentralny(W, H), W, H)).toBe("200,0,600,0");
        expect(odczytajKadr("275,0,450,600,0", W, H)).toEqual(
            kadrCentralny(W, H, 0, P),
        );
        // Zaokrąglona wysokość (300 × 4/3 = 400, a tu 401) → nadal portret.
        expect(odczytajKadr("0,0,300,401,0", W, H).proporcja).toBe(P);
    });

    it("zmiana kształtu trzyma środek i mieści się w zdjęciu", () => {
        const kwadrat = { x: 350, y: 150, bok: 300, obrot: 0, proporcja: 1 };
        const portret = zmienProporcje(kwadrat, PROPORCJE.portret, W, H);
        expect(portret).toMatchObject({ x: 350, bok: 300, obrot: 0 });
        expect(portret.y).toBeCloseTo(100);
        expect(portret.proporcja).toBe(PROPORCJE.portret);
        const zPowrotem = zmienProporcje(portret, 1, W, H);
        expect(zPowrotem.y).toBeCloseTo(150);
        expect(zPowrotem).toMatchObject({ x: 350, bok: 300, proporcja: 1 });
        // Pełny kwadrat 600 nie zmieści się jako portret: zmniejsza się.
        const duzy = zmienProporcje(kadrCentralny(W, H), PROPORCJE.portret, W, H);
        expect(dosun(duzy, W, H)).toEqual(duzy);
        expect(duzy.bok).toBe(450);
    });

    it("obrót portretu: ramka zostaje portretem i mieści się w zdjęciu", () => {
        let kadr = kadrCentralny(W, H, 0, PROPORCJE.portret);
        for (let i = 0; i < 4; i += 1) {
            kadr = obroc(kadr, W, H);
            expect(kadr.proporcja).toBe(PROPORCJE.portret);
            expect(dosun(kadr, W, H)).toEqual(kadr);
        }
    });

    it("suwak odtwarza bok kadru", () => {
        const zakres = zakresBoku(W, H);
        for (const suwak of [0, 30, 100]) {
            expect(suwakZBoku(bokZeSuwaka(suwak, zakres), zakres)).toBeCloseTo(suwak);
        }
        expect(suwakZBoku(120, zakresBoku(150, 120))).toBe(0);
    });

    it("bez pliku czyści kadr z poprzedniego wysłania", () => {
        document.body.innerHTML = `
            <input type="file" id="z"><input type="hidden" id="k" value="1,2,3,0">
            <div data-kadrowanie data-plik="z" data-kadr="k">
                <div data-kadrowanie-edytor hidden>
                    <canvas data-kadrowanie-scena></canvas>
                    <input type="range" data-kadrowanie-zoom>
                    <button data-kadrowanie-obrot></button>
                    <button data-kadrowanie-automat></button>
                </div>
                <div data-kadrowanie-komunikat hidden>
                    <p data-kadrowanie-tekst></p>
                    <button data-kadrowanie-recznie></button>
                </div>
            </div>`;
        inicjujKadrowanie(document.querySelector("[data-kadrowanie]"));
        expect(document.getElementById("k").value).toBe("");
    });
});
