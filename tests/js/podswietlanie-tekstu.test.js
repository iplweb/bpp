// @vitest-environment jsdom
//
// Podświetlanie frazy wyłącznie w węzłach tekstowych
// (src/bpp/static/bpp/js/podswietlanie-tekstu.js) oraz wyszukiwarka
// rekordów powiązanych na stronie publikacji (praca-mono.js), wykonywana
// naprawdę: zdarzenie `input` na liście trzech rozdziałów.

import { describe, it, expect, beforeAll, beforeEach } from "vitest";
import { readFileSync } from "fs";
import { resolve } from "path";
import jQuery from "jquery";

const JS = resolve(__dirname, "../../src/bpp/static/bpp/js");

function zaladuj(nazwa, ...argumenty) {
    const zrodlo = readFileSync(resolve(JS, nazwa), "utf-8");
    new Function(...argumenty.map((a) => a[0]), zrodlo)(
        ...argumenty.map((a) => a[1])
    );
}

let p;

beforeAll(() => {
    zaladuj("podswietlanie-tekstu.js", ["window", window]);
    p = window.bppPodswietlanie;
});

function element(html) {
    const div = document.createElement("div");
    // Dane testowe, nie wejście użytkownika.
    div.innerHTML = html;
    return div;
}

describe("bppPodswietlanie.podswietl", () => {
    it("nie wchodzi w znaczniki ani atrybuty", () => {
        const el = element('Ala <span lang="en">Tytuł</span>');
        p.podswietl(el, "en", "x");
        expect(el.querySelector("span").getAttribute("lang")).toBe("en");
        expect(el.querySelectorAll("mark")).toHaveLength(0);
    });

    it("encja &amp; jest tekstem, fraza „amp” jej nie trafia", () => {
        const el = element("Ampicylina &amp; inne");
        p.podswietl(el, "amp", "x");
        const trafienia = [...el.querySelectorAll("mark")].map(
            (m) => m.textContent
        );
        expect(trafienia).toEqual(["Amp"]);
        expect(el.textContent).toBe("Ampicylina & inne");
    });

    it("przy „İ” (toLowerCase wydłuża napis) trafienie jest we właściwym miejscu", () => {
        const el = element("Konferencja İzmir 2020");
        p.podswietl(el, "zmir", "x");
        expect(el.querySelector("mark").textContent).toBe("zmir");
        expect(el.textContent).toBe("Konferencja İzmir 2020");
    });

    it("fraza zaczynająca się od rozwiniętego znaku obejmuje cały znak", () => {
        const el = element("İzmir");
        p.podswietl(el, "i̇zm", "x");
        expect(el.querySelector("mark").textContent).toBe("İzm");
    });

    it("wiele trafień, bez rozróżniania wielkości liter", () => {
        const el = element("ABC abc <i>aBc</i>");
        p.podswietl(el, "abc", "x", "span");
        expect(
            [...el.querySelectorAll("span.x")].map((s) => s.textContent)
        ).toEqual(["ABC", "abc", "aBc"]);
    });

    it("tekst przypominający znacznik zostaje tekstem", () => {
        const el = element("&lt;img src=x onerror=alert(1)&gt; img");
        p.podswietl(el, "img", "x");
        expect(el.querySelector("img")).toBeNull();
        expect(el.textContent).toBe("<img src=x onerror=alert(1)> img");
        expect(el.querySelectorAll("mark")).toHaveLength(2);
    });
});

describe("wyszukiwarka rekordów powiązanych (praca-mono.js)", () => {
    beforeEach(async () => {
        document.body.innerHTML = `
            <input type="text" class="related-records-search">
            <div class="related-records-count"></div>
            <ol class="related-records-list">
                <li><a href="/bpp/rekord/1/">Rozdział <span lang="en">English
                    chapter</span> <i>en</i></a></li>
                <li><a href="/bpp/rekord/2/">Obrady w İzmir</a></li>
                <li><a href="/bpp/rekord/3/">Tekst &lt;b&gt;nie znacznik&lt;/b&gt;</a></li>
            </ol>`;
        zaladuj(
            "praca-mono.js",
            ["jQuery", jQuery],
            ["django", undefined],
            ["$", jQuery]
        );
        // $(document).ready przy załadowanym dokumencie rusza asynchronicznie.
        await new Promise((r) => setTimeout(r, 0));
    });

    function szukaj(fraza) {
        jQuery(".related-records-search").val(fraza).trigger("input");
        return [...document.querySelectorAll(".related-records-list li")];
    }

    it("filtruje i podświetla, zachowując lang i href", () => {
        const pozycje = szukaj("en");
        expect(pozycje).toHaveLength(1);
        const a = pozycje[0].querySelector("a");
        expect(a.getAttribute("href")).toBe("/bpp/rekord/1/");
        expect(a.querySelector("span").getAttribute("lang")).toBe("en");
        expect(
            [...a.querySelectorAll("mark.bpp-highlight")].map((m) => m.textContent)
        ).toEqual(["En", "en"]);
        expect(document.querySelector(".related-records-count").textContent).toBe(
            "Znaleziono 1 z 3 rekordów"
        );
    });

    it("nazwy znaczników i atrybutów nie są dopasowywane", () => {
        expect(szukaj("lang")).toHaveLength(0);
    });

    it("„İzmir”: podświetlenie dokładnie na trafieniu", () => {
        const pozycje = szukaj("zmir");
        expect(pozycje).toHaveLength(1);
        expect(pozycje[0].querySelector("mark").textContent).toBe("zmir");
        expect(pozycje[0].textContent).toBe("Obrady w İzmir");
    });

    it("tekst przypominający znacznik zostaje tekstem", () => {
        const pozycje = szukaj("znacznik");
        expect(pozycje).toHaveLength(1);
        expect(pozycje[0].querySelector("b")).toBeNull();
        expect(pozycje[0].textContent).toBe("Tekst <b>nie znacznik</b>");
    });

    it("wyczyszczenie filtra przywraca wszystkie pozycje bez podświetleń", () => {
        szukaj("en");
        const pozycje = szukaj("");
        expect(pozycje).toHaveLength(3);
        expect(document.querySelectorAll(".related-records-list mark")).toHaveLength(0);
        expect(document.querySelector(".related-records-count").textContent).toBe(
            "Wszystkie rekordy (3)"
        );
    });
});

describe("grecka sigma (Σ, σ, ς)", () => {
    it("wielkie „Σ” na końcu wyrazu pasuje do wpisanego „ς”", () => {
        expect(p.zawiera("ΛΟΓΟΣ", "λογος")).toBe(true);
        const el = element("Περί ΛΟΓΟΣ");
        p.podswietl(el, "λογος", "x");
        expect(el.querySelector("mark").textContent).toBe("ΛΟΓΟΣ");
        expect(el.textContent).toBe("Περί ΛΟΓΟΣ");
    });

    it("„ς” w tekście pasuje do wpisanego „σ” i „Σ”", () => {
        expect(p.zawiera("λογος", "λογοσ")).toBe(true);
        expect(p.zawiera("λογος", "ΛΟΓΟΣ")).toBe(true);
        expect(p.trafienia("o λογος", "ΟΣ")).toEqual([[5, 7]]);
    });

    it("„σ” w środku wyrazu nadal pasuje do „Σ”", () => {
        expect(p.trafienia("ΣΟΦΙΑ σοφια", "σοφ")).toEqual([
            [0, 3],
            [6, 9],
        ]);
    });

    it("wyszukiwarka rekordów powiązanych znajduje i podświetla „ΛΟΓΟΣ”", async () => {
        document.body.innerHTML = `
            <input type="text" class="related-records-search">
            <div class="related-records-count"></div>
            <ol class="related-records-list">
                <li><a href="/bpp/rekord/1/">Rozdział ΛΟΓΟΣ</a></li>
                <li><a href="/bpp/rekord/2/">Inny rozdział</a></li>
            </ol>`;
        zaladuj(
            "praca-mono.js",
            ["jQuery", jQuery],
            ["django", undefined],
            ["$", jQuery]
        );
        await new Promise((r) => setTimeout(r, 0));

        jQuery(".related-records-search").val("λογος").trigger("input");

        const pozycje = [...document.querySelectorAll(".related-records-list li")];
        expect(pozycje).toHaveLength(1);
        expect(pozycje[0].querySelector("mark").textContent).toBe("ΛΟΓΟΣ");
    });
});
