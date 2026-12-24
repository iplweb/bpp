// Moduł redagowania, Uczelnia → „Logo i nawigacja”: podgląd pola „Grafika
// w tle stron” na makiecie strony, jasnej i ciemnej (FD#746).
//
// Wygląd tła odwzorowuje blok grafiki w tle w scss/_app-konfig.scss
// (pozycje i rozmiary jak TLO_POZYCJE / TLO_ROZMIARY w motyw-konfig.js),
// pomniejszony do szerokości makiety. Nowy plik widać od razu po wybraniu,
// przed zapisem; „Wyczyść” chowa zapisany.

export const POZYCJE = {
    "lewy-gorny": "left top",
    "prawy-gorny": "right top",
    "lewy-dolny": "left bottom",
    "prawy-dolny": "right bottom",
    gora: "center top",
    dol: "center bottom",
    srodek: "center center",
    kafelki: "left top",
    caly: "center center",
};

export const ROZMIARY = { maly: 120, sredni: 240, duzy: 420 };

// Szerokość okna, którą udaje makieta (rozmiary tła skalują się do niej).
export const SZEROKOSC_STRONY = 1280;

// Ustawienia z motywu (pozycja, rozmiar, widocznosc) i szerokość makiety
// w px → właściwości stylu warstwy z grafiką.
export function stylTla(ustawienia, szerokosc) {
    const pozycja = POZYCJE[ustawienia.pozycja] ? ustawienia.pozycja : "prawy-dolny";
    const skala = szerokosc > 0 ? szerokosc / SZEROKOSC_STRONY : 1;
    const bok = Math.max(1, Math.round((ROZMIARY[ustawienia.rozmiar] || ROZMIARY.sredni) * skala));
    const widocznosc = Number(ustawienia.widocznosc);
    return {
        backgroundPosition: POZYCJE[pozycja],
        backgroundRepeat: pozycja === "kafelki" ? "repeat" : "no-repeat",
        backgroundSize: pozycja === "caly" ? "cover" : `${bok}px auto`,
        opacity: String(Number.isFinite(widocznosc) ? widocznosc / 100 : 0.3),
    };
}

function inicjuj(kontener) {
    const formularz = kontener.closest("form");
    if (!formularz) return;
    const nazwa = kontener.dataset.pole;
    const plik = formularz.querySelector(`input[type="file"][name="${nazwa}"]`);
    const wyczysc = formularz.querySelector(`[name="${nazwa}-clear"]`);
    const brak = kontener.querySelector("[data-grafika-tla-brak]");
    const podglad = kontener.querySelector("[data-grafika-tla-podglad]");
    const warstwy = kontener.querySelectorAll("[data-grafika-tla-warstwa]");
    let ustawienia = {};
    try {
        ustawienia = JSON.parse(kontener.dataset.ustawienia || "{}");
    } catch (e) {
        if (!(e instanceof SyntaxError)) throw e;
        // Uszkodzone ustawienia — podgląd z wartościami domyślnymi.
    }
    let adresObiektu = null;

    function adres() {
        const nowy = plik && plik.files && plik.files[0];
        if (nowy) {
            if (adresObiektu) URL.revokeObjectURL(adresObiektu);
            adresObiektu = URL.createObjectURL(nowy);
            return adresObiektu;
        }
        if (kontener.dataset.adresPliku && !(wyczysc && wyczysc.checked)) {
            return kontener.dataset.adresPliku;
        }
        return "";
    }

    function odswiez() {
        const url = adres();
        brak.hidden = Boolean(url);
        podglad.hidden = !url;
        if (!url) return;
        warstwy.forEach((warstwa) => {
            const styl = stylTla(ustawienia, warstwa.clientWidth || 360);
            Object.assign(warstwa.style, styl);
            // Adres przez CSSOM (CSP: bez stylów inline w HTML-u).
            warstwa.style.backgroundImage = `url("${url.replace(/"/g, "%22")}")`;
        });
    }

    [plik, wyczysc].forEach((el) => {
        if (el) el.addEventListener("change", odswiez);
    });
    window.addEventListener("resize", odswiez);
    odswiez();
}

function inicjujWszystkie() {
    document.querySelectorAll("[data-grafika-tla]").forEach(inicjuj);
}

if (typeof document !== "undefined") {
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", inicjujWszystkie);
    } else {
        inicjujWszystkie();
    }
}
