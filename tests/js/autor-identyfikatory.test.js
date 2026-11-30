// @vitest-environment jsdom
//
// Strona autora: kopiowanie identyfikatora, także bez HTTPS (brak
// navigator.clipboard — wtedy zapasowo execCommand).
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { inicjujWiersz } from "../../src/bpp/static/bpp/js/autor-identyfikatory.js";

function wiersz() {
    document.body.innerHTML = `
        <ul><li data-id-wiersz>
            <button type="button" data-kopiuj="7004212771">
                <span class="autor-page__id-kopiuj-status"></span>
            </button>
        </li></ul>`;
    const li = document.querySelector("li");
    inicjujWiersz(li);
    const status = li.querySelector("span");
    return { li, status, przycisk: li.querySelector("button") };
}

function srodowisko({ bezpieczne, clipboard }) {
    Object.defineProperty(window, "isSecureContext", {
        value: bezpieczne,
        configurable: true,
    });
    Object.defineProperty(navigator, "clipboard", {
        value: clipboard,
        configurable: true,
    });
}

describe("autor-identyfikatory", () => {
    beforeEach(() => vi.useFakeTimers());
    afterEach(() => {
        vi.useRealTimers();
        vi.restoreAllMocks();
        delete document.execCommand;
    });

    it("HTTPS: używa navigator.clipboard", async () => {
        const writeText = vi.fn().mockResolvedValue();
        srodowisko({ bezpieczne: true, clipboard: { writeText } });
        const { przycisk, status } = wiersz();
        przycisk.click();
        await vi.advanceTimersByTimeAsync(0);
        expect(writeText).toHaveBeenCalledWith("7004212771");
        expect(status.textContent).toBe("Skopiowano");
    });

    it("bez HTTPS: kopiuje zapasowo i sprząta pole", async () => {
        srodowisko({ bezpieczne: false, clipboard: undefined });
        let skopiowane = null;
        document.execCommand = vi.fn(() => {
            skopiowane = document.activeElement.value;
            return true;
        });
        const { li, przycisk, status } = wiersz();
        przycisk.click();
        await vi.advanceTimersByTimeAsync(0);
        expect(skopiowane).toBe("7004212771");
        expect(status.textContent).toBe("Skopiowano");
        expect(li.classList.contains("autor-page__id-row--skopiowano")).toBe(true);
        expect(document.querySelector("textarea")).toBeNull();
    });

    it("odmowa: pokazuje błąd, który po chwili znika", async () => {
        srodowisko({ bezpieczne: false, clipboard: undefined });
        document.execCommand = vi.fn(() => false);
        vi.spyOn(console, "error").mockImplementation(() => {});
        const { li, przycisk, status } = wiersz();
        przycisk.click();
        await vi.advanceTimersByTimeAsync(0);
        expect(status.textContent).toBe("Nie udało się skopiować");
        expect(li.classList.contains("autor-page__id-row--skopiowano")).toBe(false);
        await vi.advanceTimersByTimeAsync(2000);
        expect(status.textContent).toBe("");
    });
});
