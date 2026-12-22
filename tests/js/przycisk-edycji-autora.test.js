// @vitest-environment jsdom
//
// Przycisk dzielony „Edycja danych autora”: strzałka otwiera menu
// (klik/dotknięcie, klawiatura), Esc/Tab/klik obok zamykają.
import { beforeEach, describe, expect, it } from "vitest";

import { inicjujPrzyciskEdycji } from "../../src/bpp/static/bpp/js/przycisk-edycji-autora.js";

function zbuduj() {
    document.body.innerHTML = `
        <p id="obok">tekst obok</p>
        <div class="edycja-autora" data-edycja-autora>
            <a class="edycja-autora__glowny" href="/admin/bpp/autor/1/change/">Edycja</a>
            <button type="button" class="edycja-autora__strzalka"
                    aria-expanded="false">▾</button>
            <ul class="edycja-autora__menu" role="menu" hidden>
                <li role="none"><a role="menuitem" href="#a">Profil</a></li>
                <li role="none"><a role="menuitem" href="#b">Podgląd</a></li>
            </ul>
        </div>`;
    const kontener = document.querySelector("[data-edycja-autora]");
    inicjujPrzyciskEdycji(kontener);
    return {
        kontener,
        strzalka: kontener.querySelector(".edycja-autora__strzalka"),
        menu: kontener.querySelector(".edycja-autora__menu"),
        pozycje: Array.from(kontener.querySelectorAll('[role="menuitem"]')),
    };
}

function klawisz(element, key) {
    element.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true }));
}

describe("przycisk edycji autora", () => {
    let el;
    beforeEach(() => {
        el = zbuduj();
    });

    it("klik myszą otwiera i zamyka menu", () => {
        el.strzalka.dispatchEvent(new MouseEvent("click", { bubbles: true, detail: 1 }));
        expect(el.menu.hidden).toBe(false);
        expect(el.strzalka.getAttribute("aria-expanded")).toBe("true");
        // Myszą — bez fokusu na pozycji.
        expect(document.activeElement).not.toBe(el.pozycje[0]);
        el.strzalka.dispatchEvent(new MouseEvent("click", { bubbles: true, detail: 1 }));
        expect(el.menu.hidden).toBe(true);
        expect(el.strzalka.getAttribute("aria-expanded")).toBe("false");
    });

    it("Enter (klik z detail 0) otwiera z fokusem na pierwszej pozycji", () => {
        el.strzalka.dispatchEvent(new MouseEvent("click", { bubbles: true, detail: 0 }));
        expect(el.menu.hidden).toBe(false);
        expect(document.activeElement).toBe(el.pozycje[0]);
    });

    it("strzałki chodzą po pozycjach, Esc zamyka i wraca na strzałkę", () => {
        klawisz(el.strzalka, "ArrowDown");
        expect(document.activeElement).toBe(el.pozycje[0]);
        klawisz(el.pozycje[0], "ArrowDown");
        expect(document.activeElement).toBe(el.pozycje[1]);
        klawisz(el.pozycje[1], "ArrowDown");
        expect(document.activeElement).toBe(el.pozycje[0]);
        klawisz(el.pozycje[0], "ArrowUp");
        expect(document.activeElement).toBe(el.pozycje[1]);
        klawisz(el.pozycje[1], "Home");
        expect(document.activeElement).toBe(el.pozycje[0]);
        klawisz(el.pozycje[0], "Escape");
        expect(el.menu.hidden).toBe(true);
        expect(document.activeElement).toBe(el.strzalka);
    });

    it("strzałka w górę otwiera na ostatniej pozycji", () => {
        klawisz(el.strzalka, "ArrowUp");
        expect(document.activeElement).toBe(el.pozycje[1]);
    });

    it("Tab i klik obok zamykają menu", () => {
        klawisz(el.strzalka, "ArrowDown");
        klawisz(el.pozycje[0], "Tab");
        expect(el.menu.hidden).toBe(true);
        klawisz(el.strzalka, "ArrowDown");
        document.getElementById("obok").dispatchEvent(
            new MouseEvent("click", { bubbles: true }),
        );
        expect(el.menu.hidden).toBe(true);
    });
});
