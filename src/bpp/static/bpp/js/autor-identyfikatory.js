// Wiersze identyfikatorów na podstronie autora: kopiowanie do schowka.
//
// Każdy wiersz ma przycisk [data-kopiuj] (dostępny z klawiatury). Klik w
// dowolne miejsce wiersza POZA linkiem przekazujemy do tego przycisku — więc
// „klik w wiersz kopiuje, klik w link przenosi na stronę docelową”.
import { _ } from "./tlumacz.js";

const CZAS_KOMUNIKATU_MS = 1500;

// Zapasowo bez HTTPS (np. serwer testowy po http): przeglądarka nie udostępnia
// wtedy navigator.clipboard. Zwraca, czy kopiowanie się udało.
function kopiujZapasowo(tekst) {
    const aktywny = document.activeElement;
    const pole = document.createElement("textarea");
    pole.value = tekst;
    pole.setAttribute("readonly", "");
    pole.style.position = "fixed";
    pole.style.opacity = "0";
    document.body.appendChild(pole);
    try {
        pole.focus({ preventScroll: true });
        pole.select();
        return document.execCommand("copy");
    } finally {
        pole.remove();
        // Fokus wraca na przycisk — ważne przy obsłudze z klawiatury.
        if (aktywny) aktywny.focus({ preventScroll: true });
    }
}

async function doSchowka(tekst) {
    if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(tekst);
    } else if (!kopiujZapasowo(tekst)) {
        throw new Error("Przeglądarka odrzuciła kopiowanie do schowka");
    }
}

async function kopiuj(przycisk) {
    const status = przycisk.querySelector(".autor-page__id-kopiuj-status");
    const wiersz = przycisk.closest("[data-id-wiersz]");
    let skopiowano = true;
    try {
        await doSchowka(przycisk.dataset.kopiuj);
    } catch (blad) {
        // Schowek bywa niedostępny (np. odmowa uprawnień) — informujemy,
        // zamiast udawać sukces.
        console.error("Nie udało się skopiować identyfikatora", blad);
        skopiowano = false;
    }
    if (status) {
        status.textContent = skopiowano
            ? _("Skopiowano")
            : _("Nie udało się skopiować");
    }
    if (wiersz && skopiowano) wiersz.classList.add("autor-page__id-row--skopiowano");
    setTimeout(() => {
        if (status) status.textContent = "";
        if (wiersz) wiersz.classList.remove("autor-page__id-row--skopiowano");
    }, CZAS_KOMUNIKATU_MS);
}

export function inicjujWiersz(wiersz) {
    const przycisk = wiersz.querySelector("[data-kopiuj]");
    if (!przycisk) return;
    przycisk.addEventListener("click", (zdarzenie) => {
        zdarzenie.stopPropagation();
        kopiuj(przycisk);
    });
    wiersz.addEventListener("click", (zdarzenie) => {
        // Klik w link → zwykła nawigacja, bez kopiowania.
        if (zdarzenie.target.closest("a")) return;
        kopiuj(przycisk);
    });
}

function inicjujWszystkie() {
    document.querySelectorAll("[data-id-wiersz]").forEach(inicjujWiersz);
}

if (typeof document !== "undefined") {
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", inicjujWszystkie);
    } else {
        inicjujWszystkie();
    }
}
