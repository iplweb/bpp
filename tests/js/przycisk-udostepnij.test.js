// @vitest-environment jsdom
//
// Przycisk „Udostępnij”: Web Share API (telefon) albo menu „Kopiuj link”
// / „Wyślij mailem” (komputer), budowa adresu i linku mailto.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
    adresDoUdostepnienia,
    czyNatywneUdostepnianie,
    inicjujPrzycisk,
    oczyscAdres,
    zbudujMailto,
} from "../../src/bpp/static/bpp/js/przycisk-udostepnij.js";

function zbuduj({ tytul = "Praca o „kotach” & psach", adres } = {}) {
    document.body.innerHTML = `
        <p id="obok">tekst obok</p>
        <div class="udostepnij" data-udostepnij data-tytul="${tytul}"
             ${adres ? `data-adres="${adres}"` : ""}>
            <button type="button" class="udostepnij__przycisk"
                    aria-expanded="false">Udostępnij</button>
            <span class="udostepnij__status"></span>
            <div class="udostepnij__menu" role="menu" hidden>
                <button type="button" class="udostepnij__pozycja" role="menuitem"
                        data-akcja="kopiuj">Kopiuj link</button>
                <a class="udostepnij__pozycja" role="menuitem" data-akcja="mail"
                   href="mailto:">Wyślij mailem</a>
                <input class="udostepnij__adres" readonly hidden/>
            </div>
        </div>`;
    const kontener = document.querySelector("[data-udostepnij]");
    // Tytuł z cudzysłowami ustawiamy wprost — atrybut w szablonie HTML-a
    // byłby uciekany przez Django.
    kontener.dataset.tytul = tytul;
    return {
        kontener,
        przycisk: kontener.querySelector(".udostepnij__przycisk"),
        menu: kontener.querySelector(".udostepnij__menu"),
        status: kontener.querySelector(".udostepnij__status"),
        kopiuj: kontener.querySelector('[data-akcja="kopiuj"]'),
        mail: kontener.querySelector('[data-akcja="mail"]'),
        pole: kontener.querySelector(".udostepnij__adres"),
    };
}

describe("oczyscAdres", () => {
    it("usuwa parametry śledzące i kotwicę, zostawia resztę", () => {
        expect(
            oczyscAdres(
                "https://bpp.example/bpp/rekord/x/?utm_source=fb&strona=2&fbclid=abc#autorzy",
            ),
        ).toBe("https://bpp.example/bpp/rekord/x/?strona=2");
    });

    it("bez parametrów zostawia adres bez zmian", () => {
        expect(oczyscAdres("https://bpp.example/bpp/autor/jan/")).toBe(
            "https://bpp.example/bpp/autor/jan/",
        );
    });
});

describe("adresDoUdostepnienia", () => {
    afterEach(() => {
        document.head.innerHTML = "";
    });

    it("najpierw jawny data-adres", () => {
        const { kontener } = zbuduj({ adres: "https://bpp.example/bpp/autor/jan/" });
        expect(adresDoUdostepnienia(kontener)).toBe(
            "https://bpp.example/bpp/autor/jan/",
        );
    });

    it("potem link rel=canonical", () => {
        document.head.innerHTML =
            '<link rel="canonical" href="https://bpp.example/bpp/rekord/praca/">';
        const { kontener } = zbuduj();
        expect(adresDoUdostepnienia(kontener)).toBe(
            "https://bpp.example/bpp/rekord/praca/",
        );
    });

    it("na końcu bieżący adres bez parametrów śledzących", () => {
        const { kontener } = zbuduj();
        const dokument = {
            querySelector: () => null,
            location: { href: "https://bpp.example/a/?gclid=1&q=2" },
        };
        expect(adresDoUdostepnienia(kontener, dokument)).toBe(
            "https://bpp.example/a/?q=2",
        );
    });
});

describe("zbudujMailto", () => {
    it("koduje temat i treść (spacje jako %20, polskie znaki, &)", () => {
        const mailto = zbudujMailto(
            "Zażółć gęślą & jaźń",
            "https://bpp.example/a/?x=1&y=2",
        );
        expect(mailto).toBe(
            "mailto:?subject=Za%C5%BC%C3%B3%C5%82%C4%87%20g%C4%99%C5%9Bl%C4%85" +
                "%20%26%20ja%C5%BA%C5%84" +
                "&body=https%3A%2F%2Fbpp.example%2Fa%2F%3Fx%3D1%26y%3D2",
        );
        const sparsowany = new URL(mailto);
        expect(sparsowany.searchParams.get("subject")).toBe("Zażółć gęślą & jaźń");
        expect(sparsowany.searchParams.get("body")).toBe(
            "https://bpp.example/a/?x=1&y=2",
        );
    });
});

describe("czyNatywneUdostepnianie", () => {
    it("tylko gdy navigator.share jest funkcją", () => {
        expect(czyNatywneUdostepnianie({ share: () => {} })).toBe(true);
        expect(czyNatywneUdostepnianie({})).toBe(false);
        expect(czyNatywneUdostepnianie(undefined)).toBe(false);
    });
});

describe("inicjujPrzycisk", () => {
    beforeEach(() => {
        Object.defineProperty(window, "isSecureContext", {
            value: true,
            configurable: true,
        });
    });
    afterEach(() => {
        vi.useRealTimers();
        vi.restoreAllMocks();
        delete document.execCommand;
    });

    it("z Web Share API woła navigator.share i nie otwiera menu", async () => {
        const el = zbuduj({ adres: "https://bpp.example/r/" });
        const share = vi.fn().mockResolvedValue(undefined);
        inicjujPrzycisk(el.kontener, { nawigator: { share } });

        el.przycisk.click();
        await Promise.resolve();

        expect(share).toHaveBeenCalledWith({
            title: "Praca o „kotach” & psach",
            url: "https://bpp.example/r/",
        });
        expect(el.menu.hidden).toBe(true);
    });

    it("anulowanie systemowego menu (AbortError) nie otwiera menu", async () => {
        const el = zbuduj();
        const blad = new DOMException("anulowano", "AbortError");
        const share = vi.fn().mockRejectedValue(blad);
        inicjujPrzycisk(el.kontener, { nawigator: { share } });

        el.przycisk.click();
        await vi.waitFor(() => expect(share).toHaveBeenCalled());
        await Promise.resolve();
        expect(el.menu.hidden).toBe(true);
    });

    it("bez Web Share API rozwija menu z linkiem mailto", () => {
        const el = zbuduj({ tytul: "Tytuł", adres: "https://bpp.example/r/" });
        inicjujPrzycisk(el.kontener, { nawigator: {} });

        el.przycisk.click();

        expect(el.menu.hidden).toBe(false);
        expect(el.przycisk.getAttribute("aria-expanded")).toBe("true");
        expect(el.mail.getAttribute("href")).toBe(
            "mailto:?subject=Tytu%C5%82&body=https%3A%2F%2Fbpp.example%2Fr%2F",
        );
        expect(document.activeElement).toBe(el.kopiuj);
    });

    it("Esc i klik obok zamykają menu", () => {
        const el = zbuduj();
        inicjujPrzycisk(el.kontener, { nawigator: {} });

        el.przycisk.click();
        document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
        expect(el.menu.hidden).toBe(true);
        expect(el.przycisk.getAttribute("aria-expanded")).toBe("false");
        expect(document.activeElement).toBe(el.przycisk);

        el.przycisk.click();
        document.getElementById("obok").click();
        expect(el.menu.hidden).toBe(true);
    });

    it("strzałki przechodzą między pozycjami menu", () => {
        const el = zbuduj();
        inicjujPrzycisk(el.kontener, { nawigator: {} });
        el.przycisk.click();

        el.menu.dispatchEvent(
            new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true }),
        );
        expect(document.activeElement).toBe(el.mail);
        el.menu.dispatchEvent(
            new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true }),
        );
        expect(document.activeElement).toBe(el.kopiuj);
    });

    it("Kopiuj link kopiuje adres i pokazuje „Skopiowano”", async () => {
        vi.useFakeTimers();
        const el = zbuduj({ adres: "https://bpp.example/r/" });
        const writeText = vi.fn().mockResolvedValue(undefined);
        inicjujPrzycisk(el.kontener, { nawigator: { clipboard: { writeText } } });

        el.przycisk.click();
        el.kopiuj.click();
        await vi.waitFor(() => expect(el.status.textContent).toBe("Skopiowano"));

        expect(writeText).toHaveBeenCalledWith("https://bpp.example/r/");
        expect(el.menu.hidden).toBe(true);
        vi.advanceTimersByTime(2500);
        expect(el.status.textContent).toBe("");
    });

    it("bez schowka zaznacza pole z adresem", async () => {
        const el = zbuduj({ adres: "https://bpp.example/r/" });
        document.execCommand = vi.fn().mockReturnValue(false);
        inicjujPrzycisk(el.kontener, { nawigator: {} });

        el.przycisk.click();
        el.kopiuj.click();
        await vi.waitFor(() =>
            expect(el.status.textContent).toContain("skopiuj go"),
        );

        expect(el.pole.hidden).toBe(false);
        expect(el.pole.value).toBe("https://bpp.example/r/");
        expect(document.activeElement).toBe(el.pole);
        expect(el.menu.hidden).toBe(false);
    });
});
