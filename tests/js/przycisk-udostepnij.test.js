// @vitest-environment jsdom
//
// Przycisk „Udostępnij”: Web Share API (telefon) albo menu „Kopiuj link”
// / „Wyślij mailem” (komputer), budowa adresu i linku mailto; na stronie
// pracy dodatkowo grupa cytowania (opis bibliograficzny, BibTeX).
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
    adresDoUdostepnienia,
    czyNatywneUdostepnianie,
    inicjujPrzycisk,
    normalizujOpis,
    oczyscAdres,
    pobierzBibtex,
    pokazKomunikat,
    zbudujMailto,
} from "../../src/bpp/static/bpp/js/przycisk-udostepnij.js";

function zbuduj({ tytul = "Praca o „kotach” & psach", adres, cytowanie = false } = {}) {
    const atrybutyCytowania = cytowanie
        ? 'data-zawsze-menu data-bibtex-url="/bpp/api/bibtex/wydawnictwo_ciagle/2/"'
        : "";
    const pozycjeCytowania = cytowanie
        ? `<li role="separator"><hr/></li>
           <li role="none"><a href="#" role="menuitem"
                  data-akcja="kopiuj-opis">Kopiuj opis bibliograficzny</a></li>
           <li role="none"><a href="#" role="menuitem"
                  data-akcja="kopiuj-bibtex">Kopiuj BibTeX</a></li>
           <li role="none"><a href="/bpp/api/bibtex/wydawnictwo_ciagle/2/?pobierz=1"
                  role="menuitem" data-akcja="pobierz-bibtex" download>Pobierz</a></li>`
        : "";
    document.body.innerHTML = `
        <p id="obok">tekst obok</p>
        <div class="udostepnij" data-udostepnij data-tytul="${tytul}"
             ${adres ? `data-adres="${adres}"` : ""} ${atrybutyCytowania}>
            <button type="button" class="udostepnij__przycisk"
                    aria-expanded="false">Udostępnij</button>
            <ul class="menu vertical udostepnij__menu" role="menu" hidden>
                <li role="none" hidden><a href="#" role="menuitem"
                       data-akcja="systemowe">Udostępnij…</a></li>
                <li role="none"><a href="#" role="menuitem"
                       data-akcja="kopiuj">Kopiuj link</a></li>
                <li role="none"><a href="mailto:" role="menuitem"
                       data-akcja="mail">Wyślij link mailem</a></li>
                ${pozycjeCytowania}
                <li role="none"><textarea class="udostepnij__pole" readonly hidden></textarea></li>
            </ul>
        </div>`;
    const kontener = document.querySelector("[data-udostepnij]");
    // Tytuł z cudzysłowami ustawiamy wprost — atrybut w szablonie HTML-a
    // byłby uciekany przez Django.
    kontener.dataset.tytul = tytul;
    if (cytowanie) {
        kontener.dataset.opis = "  Kowalska A.\n  Koty &   psy.  2025. ";
    }
    return {
        kontener,
        przycisk: kontener.querySelector(".udostepnij__przycisk"),
        menu: kontener.querySelector(".udostepnij__menu"),
        systemowe: kontener.querySelector('[data-akcja="systemowe"]'),
        kopiuj: kontener.querySelector('[data-akcja="kopiuj"]'),
        mail: kontener.querySelector('[data-akcja="mail"]'),
        opis: kontener.querySelector('[data-akcja="kopiuj-opis"]'),
        bibtex: kontener.querySelector('[data-akcja="kopiuj-bibtex"]'),
        pobierzBib: kontener.querySelector('[data-akcja="pobierz-bibtex"]'),
        pole: kontener.querySelector(".udostepnij__pole"),
    };
}

const BIBTEX = "@article{kowalska2025,\n  title = {Koty},\n}";

function odpowiedzBibtex(status = 200, dane = { bibtex: BIBTEX }) {
    return vi.fn().mockResolvedValue({
        ok: status === 200,
        status,
        json: async () => dane,
    });
}

const klikMysza = (el) =>
    el.dispatchEvent(new MouseEvent("click", { bubbles: true, detail: 1 }));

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
            expect(dymek()?.textContent).toBe("Skopiowano link"),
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

    it("bez schowka zaznacza pole z tekstem", async () => {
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

describe("normalizujOpis / pobierzBibtex", () => {
    it("opis bibliograficzny to jeden wiersz bez nadmiarowych spacji", () => {
        expect(normalizujOpis("  Kowalska A.\n  Koty &   psy. ")).toBe(
            "Kowalska A. Koty & psy.",
        );
        expect(normalizujOpis(undefined)).toBe("");
    });

    it("BibTeX z endpointu JSON (pole bibtex)", async () => {
        const pobierz = odpowiedzBibtex();
        await expect(pobierzBibtex("/bpp/api/bibtex/x/1/", pobierz)).resolves.toBe(
            BIBTEX,
        );
        expect(pobierz.mock.calls[0][0]).toBe("/bpp/api/bibtex/x/1/");
    });

    it("błąd HTTP endpointu BibTeX to wyjątek", async () => {
        await expect(
            pobierzBibtex("/x/", odpowiedzBibtex(404, { error: "brak" })),
        ).rejects.toThrow("HTTP 404");
    });
});

describe("strona pracy: grupa cytowania", () => {
    beforeEach(() => {
        Object.defineProperty(window, "isSecureContext", {
            value: true,
            configurable: true,
        });
    });
    afterEach(() => vi.restoreAllMocks());

    it("z Web Share API przycisk i tak otwiera menu, z pozycją „Udostępnij…”", async () => {
        const el = zbuduj({ cytowanie: true, adres: "https://bpp.example/r/" });
        const share = vi.fn().mockResolvedValue(undefined);
        inicjujPrzycisk(el.kontener, {
            nawigator: { share },
            pobierz: odpowiedzBibtex(),
        });

        klikMysza(el.przycisk);
        expect(el.menu.hidden).toBe(false);
        expect(share).not.toHaveBeenCalled();
        expect(el.systemowe.closest("li").hidden).toBe(false);

        el.systemowe.click();
        await vi.waitFor(() => expect(share).toHaveBeenCalled());
        expect(share.mock.calls[0][0].url).toBe("https://bpp.example/r/");
        expect(el.menu.hidden).toBe(true);
    });

    it("bez Web Share API pozycja „Udostępnij…” jest ukryta", () => {
        const el = zbuduj({ cytowanie: true });
        inicjujPrzycisk(el.kontener, { nawigator: {}, pobierz: odpowiedzBibtex() });
        expect(el.systemowe.closest("li").hidden).toBe(true);
    });

    it("„Kopiuj opis bibliograficzny” kopiuje sam tekst opisu", async () => {
        const el = zbuduj({ cytowanie: true });
        const writeText = vi.fn().mockResolvedValue(undefined);
        inicjujPrzycisk(el.kontener, {
            nawigator: { clipboard: { writeText } },
            pobierz: odpowiedzBibtex(),
        });

        klikMysza(el.przycisk);
        el.opis.click();
        await vi.waitFor(() =>
            expect(dymek()?.textContent).toBe("Skopiowano opis bibliograficzny"),
        );
        expect(writeText).toHaveBeenCalledWith("Kowalska A. Koty & psy. 2025.");
    });

    it("„Kopiuj BibTeX” kopiuje BibTeX z endpointu (pobrany raz)", async () => {
        const el = zbuduj({ cytowanie: true });
        const writeText = vi.fn().mockResolvedValue(undefined);
        const pobierz = odpowiedzBibtex();
        inicjujPrzycisk(el.kontener, {
            nawigator: { clipboard: { writeText } },
            pobierz,
        });

        klikMysza(el.przycisk);
        el.bibtex.click();
        await vi.waitFor(() => expect(dymek()?.textContent).toBe("Skopiowano BibTeX"));
        expect(writeText).toHaveBeenCalledWith(BIBTEX);

        klikMysza(el.przycisk);
        el.bibtex.click();
        await vi.waitFor(() => expect(writeText).toHaveBeenCalledTimes(2));
        // Pobranie przy otwarciu menu + cache: jedno zapytanie.
        expect(pobierz).toHaveBeenCalledTimes(1);
    });

    it("błąd pobierania BibTeX daje komunikat zamiast kopiowania", async () => {
        const el = zbuduj({ cytowanie: true });
        const writeText = vi.fn().mockResolvedValue(undefined);
        vi.spyOn(console, "error").mockImplementation(() => {});
        vi.spyOn(console, "debug").mockImplementation(() => {});
        inicjujPrzycisk(el.kontener, {
            nawigator: { clipboard: { writeText } },
            pobierz: odpowiedzBibtex(500),
        });

        klikMysza(el.przycisk);
        el.bibtex.click();
        await vi.waitFor(() =>
            expect(dymek()?.textContent).toBe("Nie udało się skopiować: BibTeX"),
        );
        expect(dymek().className).toContain("callout alert");
        expect(writeText).not.toHaveBeenCalled();
    });

    it("„Pobierz plik BibTeX” to zwykły link (pobranie) i zamyka menu", () => {
        const el = zbuduj({ cytowanie: true });
        inicjujPrzycisk(el.kontener, { nawigator: {}, pobierz: odpowiedzBibtex() });
        klikMysza(el.przycisk);

        const zdarzenie = new MouseEvent("click", { bubbles: true, cancelable: true });
        el.pobierzBib.dispatchEvent(zdarzenie);

        // Domyślna akcja linku (pobranie pliku) nie jest blokowana.
        expect(zdarzenie.defaultPrevented).toBe(false);
        expect(el.menu.hidden).toBe(true);
    });

    it("strona autora (bez cytowania) z Web Share API od razu udostępnia", async () => {
        const el = zbuduj();
        const share = vi.fn().mockResolvedValue(undefined);
        inicjujPrzycisk(el.kontener, { nawigator: { share } });
        klikMysza(el.przycisk);
        await vi.waitFor(() => expect(share).toHaveBeenCalled());
        expect(el.menu.hidden).toBe(true);
    });
});
