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
    pokazKomunikat,
    zbudujMailto,
} from "../../src/bpp/static/bpp/js/przycisk-udostepnij.js";

function zbuduj({ tytul = "Praca o „kotach” & psach", adres } = {}) {
    document.body.innerHTML = `
        <p id="obok">tekst obok</p>
        <div class="udostepnij" data-udostepnij data-tytul="${tytul}"
             ${adres ? `data-adres="${adres}"` : ""}>
            <button type="button" class="udostepnij__przycisk"
                    aria-expanded="false">Udostępnij</button>
            <ul class="menu vertical udostepnij__menu" role="menu" hidden>
                <li role="none"><a href="#" role="menuitem"
                       data-akcja="kopiuj">Kopiuj link</a></li>
                <li role="none"><a href="mailto:" role="menuitem"
                       data-akcja="mail">Wyślij mailem</a></li>
                <li role="none"><input class="udostepnij__adres" readonly hidden/></li>
            </ul>
        </div>`;
    const kontener = document.querySelector("[data-udostepnij]");
    // Tytuł z cudzysłowami ustawiamy wprost — atrybut w szablonie HTML-a
    // byłby uciekany przez Django.
    kontener.dataset.tytul = tytul;
    return {
        kontener,
        przycisk: kontener.querySelector(".udostepnij__przycisk"),
        menu: kontener.querySelector(".udostepnij__menu"),
        kopiuj: kontener.querySelector('[data-akcja="kopiuj"]'),
        mail: kontener.querySelector('[data-akcja="mail"]'),
        pole: kontener.querySelector(".udostepnij__adres"),
    };
}

const dymek = () => document.querySelector(".udostepnij-toast__dymek");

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

describe("pokazKomunikat", () => {
    it("nowy komunikat zastępuje poprzedni (jeden dymek naraz)", () => {
        pokazKomunikat("pierwszy");
        pokazKomunikat("drugi", "warning");
        const dymki = document.querySelectorAll(".udostepnij-toast__dymek");
        expect(dymki).toHaveLength(1);
        expect(dymki[0].textContent).toBe("drugi");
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

        // Klik myszą: detail = liczba kliknięć (≥ 1).
        el.przycisk.dispatchEvent(new MouseEvent("click", { bubbles: true, detail: 1 }));

        expect(el.menu.hidden).toBe(false);
        expect(el.przycisk.getAttribute("aria-expanded")).toBe("true");
        expect(el.mail.getAttribute("href")).toBe(
            "mailto:?subject=Tytu%C5%82&body=https%3A%2F%2Fbpp.example%2Fr%2F",
        );
        // Otwarte myszą: bez podświetlonej pozycji, jak podmenu paska.
        expect(document.activeElement).not.toBe(el.kopiuj);
    });

    it("otwarte z klawiatury (Enter) daje fokus pierwszej pozycji", () => {
        const el = zbuduj();
        inicjujPrzycisk(el.kontener, { nawigator: {} });

        // Enter/Spacja na <button> → click z detail === 0.
        el.przycisk.dispatchEvent(new MouseEvent("click", { bubbles: true, detail: 0 }));

        expect(el.menu.hidden).toBe(false);
        expect(document.activeElement).toBe(el.kopiuj);
    });

    it("strzałka w dół na przycisku przenosi fokus do otwartego menu", () => {
        const el = zbuduj();
        inicjujPrzycisk(el.kontener, { nawigator: {} });
        el.przycisk.dispatchEvent(new MouseEvent("click", { bubbles: true, detail: 1 }));

        el.przycisk.dispatchEvent(
            new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true }),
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
        el.przycisk.dispatchEvent(new MouseEvent("click", { bubbles: true, detail: 0 }));

        el.menu.dispatchEvent(
            new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true }),
        );
        expect(document.activeElement).toBe(el.mail);
        el.menu.dispatchEvent(
            new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true }),
        );
        expect(document.activeElement).toBe(el.kopiuj);
    });

    it("Kopiuj link kopiuje adres i pokazuje dymek „Skopiowano”", async () => {
        vi.useFakeTimers();
        const el = zbuduj({ adres: "https://bpp.example/r/" });
        const writeText = vi.fn().mockResolvedValue(undefined);
        inicjujPrzycisk(el.kontener, { nawigator: { clipboard: { writeText } } });

        el.przycisk.click();
        el.kopiuj.click();
        await vi.waitFor(() =>
            expect(dymek()?.textContent).toBe("Skopiowano link do schowka"),
        );

        expect(writeText).toHaveBeenCalledWith("https://bpp.example/r/");
        expect(el.menu.hidden).toBe(true);
        // Dymek poza przyciskiem (nie przesuwa go), w kontenerze aria-live.
        expect(el.kontener.contains(dymek())).toBe(false);
        expect(dymek().className).toContain("callout success");
        const kontenerToastu = document.querySelector(".udostepnij-toast");
        expect(kontenerToastu.getAttribute("aria-live")).toBe("polite");
        vi.advanceTimersByTime(3500);
        expect(dymek()).toBeNull();
    });

    it("bez schowka zaznacza pole z adresem", async () => {
        const el = zbuduj({ adres: "https://bpp.example/r/" });
        document.execCommand = vi.fn().mockReturnValue(false);
        inicjujPrzycisk(el.kontener, { nawigator: {} });

        el.przycisk.click();
        el.kopiuj.click();
        await vi.waitFor(() => expect(dymek()?.textContent).toContain("skopiuj go"));
        expect(dymek().className).toContain("callout warning");

        expect(el.pole.hidden).toBe(false);
        expect(el.pole.value).toBe("https://bpp.example/r/");
        expect(document.activeElement).toBe(el.pole);
        expect(el.menu.hidden).toBe(false);
    });
});
