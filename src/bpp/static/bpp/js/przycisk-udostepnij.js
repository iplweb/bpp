// Przycisk „Udostępnij” na publicznej stronie pracy i autora
// (szablon: browse/_przycisk_udostepnij.html).
//
// Gdzie jest Web Share API (głównie telefony) — klik otwiera natywne menu
// udostępniania systemu. Gdzie go nie ma (komputer) — klik rozwija małe menu:
// „Kopiuj link” i „Wyślij mailem”.

const CZAS_KOMUNIKATU_MS = 2000;

// Parametry śledzące, których nie przekazujemy dalej w udostępnianym adresie.
const PARAMETRY_SLEDZACE = /^(utm_.*|fbclid|gclid|dclid|msclkid|mc_cid|mc_eid|yclid|_ga|igshid)$/i;

// Adres bez parametrów śledzących i bez kotwicy.
export function oczyscAdres(href) {
    let adres;
    try {
        adres = new URL(href);
    } catch (blad) {
        if (blad instanceof TypeError) return href; // nie-URL: zostawiamy jak jest
        throw blad;
    }
    for (const klucz of Array.from(adres.searchParams.keys())) {
        if (PARAMETRY_SLEDZACE.test(klucz)) adres.searchParams.delete(klucz);
    }
    adres.hash = "";
    return adres.toString();
}

// Kolejność: jawny data-adres z szablonu → <link rel="canonical"> →
// bieżący adres bez parametrów śledzących.
export function adresDoUdostepnienia(kontener, dokument = document) {
    if (kontener && kontener.dataset.adres) return kontener.dataset.adres;
    const kanoniczny = dokument.querySelector('link[rel="canonical"]');
    if (kanoniczny && kanoniczny.href) return kanoniczny.href;
    return oczyscAdres(dokument.location.href);
}

export function tytulDoUdostepnienia(kontener, dokument = document) {
    const tytul = kontener && kontener.dataset.tytul;
    return (tytul || dokument.title || "").trim();
}

// mailto wg RFC 6068: wartości kodowane procentowo (spacja = %20, nie „+”).
export function zbudujMailto(tytul, adres) {
    return (
        "mailto:?subject=" +
        encodeURIComponent(tytul) +
        "&body=" +
        encodeURIComponent(adres)
    );
}

export function czyNatywneUdostepnianie(nawigator) {
    return Boolean(nawigator) && typeof nawigator.share === "function";
}

// Zapasowo bez navigator.clipboard (np. serwer po http): pokazujemy pole
// z adresem, zaznaczamy je i próbujemy execCommand("copy"). Zwraca, czy
// kopiowanie się udało — jeśli nie, adres zostaje zaznaczony do Ctrl+C.
function kopiujZapasowo(pole, adres) {
    pole.value = adres;
    pole.hidden = false;
    pole.focus({ preventScroll: true });
    pole.select();
    if (typeof document.execCommand !== "function") return false;
    try {
        return document.execCommand("copy");
    } catch (blad) {
        // Część przeglądarek rzuca zamiast zwrócić false.
        console.warn("execCommand('copy') odrzucone", blad);
        return false;
    }
}

export function inicjujPrzycisk(kontener, opcje = {}) {
    const nawigator = opcje.nawigator || navigator;
    const przycisk = kontener.querySelector(".udostepnij__przycisk");
    const menu = kontener.querySelector(".udostepnij__menu");
    const status = kontener.querySelector(".udostepnij__status");
    const pole = kontener.querySelector(".udostepnij__adres");
    const mail = kontener.querySelector('[data-akcja="mail"]');
    const kopiuj = kontener.querySelector('[data-akcja="kopiuj"]');
    if (!przycisk || !menu) return;

    let zegar = null;
    const pozycje = () => Array.from(menu.querySelectorAll('[role="menuitem"]'));

    function pokazStatus(tekst) {
        if (!status) return;
        status.textContent = tekst;
        clearTimeout(zegar);
        zegar = setTimeout(() => {
            status.textContent = "";
        }, CZAS_KOMUNIKATU_MS);
    }

    function otworz() {
        const adres = adresDoUdostepnienia(kontener);
        if (mail) mail.href = zbudujMailto(tytulDoUdostepnienia(kontener), adres);
        if (pole) pole.hidden = true;
        menu.hidden = false;
        kontener.classList.add("udostepnij--otwarte");
        przycisk.setAttribute("aria-expanded", "true");
        const pierwsza = pozycje()[0];
        if (pierwsza) pierwsza.focus();
    }

    function zamknij(przywrocFokus) {
        if (menu.hidden) return;
        menu.hidden = true;
        kontener.classList.remove("udostepnij--otwarte");
        przycisk.setAttribute("aria-expanded", "false");
        if (przywrocFokus) przycisk.focus();
    }

    async function udostepnijNatywnie() {
        const dane = {
            title: tytulDoUdostepnienia(kontener),
            url: adresDoUdostepnienia(kontener),
        };
        try {
            await nawigator.share(dane);
        } catch (blad) {
            // Użytkownik zamknął systemowe menu — nic więcej nie robimy.
            if (blad && blad.name === "AbortError") return;
            // Inna odmowa (np. brak uprawnień) — dajemy menu zapasowe.
            console.warn("navigator.share odrzucone, pokazuję menu", blad);
            otworz();
        }
    }

    przycisk.addEventListener("click", () => {
        if (czyNatywneUdostepnianie(nawigator)) {
            udostepnijNatywnie();
        } else if (menu.hidden) {
            otworz();
        } else {
            zamknij(false);
        }
    });

    if (kopiuj) {
        kopiuj.addEventListener("click", async () => {
            const adres = adresDoUdostepnienia(kontener);
            if (nawigator.clipboard && window.isSecureContext) {
                try {
                    await nawigator.clipboard.writeText(adres);
                    zamknij(true);
                    pokazStatus("Skopiowano");
                    return;
                } catch (blad) {
                    console.warn("Schowek niedostępny, zaznaczam adres", blad);
                }
            }
            if (pole && kopiujZapasowo(pole, adres)) {
                zamknij(true);
                pokazStatus("Skopiowano");
            } else {
                pokazStatus("Adres zaznaczony — skopiuj go (Ctrl+C)");
            }
        });
    }

    if (mail) {
        // Po wyborze klienta poczty menu nie jest już potrzebne.
        mail.addEventListener("click", () => zamknij(false));
    }

    menu.addEventListener("keydown", (zdarzenie) => {
        const lista = pozycje();
        const biezacy = lista.indexOf(document.activeElement);
        let cel = null;
        switch (zdarzenie.key) {
            case "ArrowDown":
                cel = lista[(biezacy + 1) % lista.length];
                break;
            case "ArrowUp":
                cel = lista[(biezacy - 1 + lista.length) % lista.length];
                break;
            case "Home":
                cel = lista[0];
                break;
            case "End":
                cel = lista[lista.length - 1];
                break;
            case "Tab":
                zamknij(false);
                return;
            default:
                return;
        }
        zdarzenie.preventDefault();
        if (cel) cel.focus();
    });

    przycisk.addEventListener("keydown", (zdarzenie) => {
        if (zdarzenie.key === "ArrowDown" && menu.hidden) {
            zdarzenie.preventDefault();
            if (czyNatywneUdostepnianie(nawigator)) {
                udostepnijNatywnie();
            } else {
                otworz();
            }
        }
    });

    document.addEventListener("keydown", (zdarzenie) => {
        if (zdarzenie.key === "Escape" && !menu.hidden) zamknij(true);
    });

    document.addEventListener("click", (zdarzenie) => {
        if (!menu.hidden && !kontener.contains(zdarzenie.target)) zamknij(false);
    });
}

function inicjujWszystkie() {
    document.querySelectorAll("[data-udostepnij]").forEach((kontener) => {
        inicjujPrzycisk(kontener);
    });
}

if (typeof document !== "undefined") {
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", inicjujWszystkie);
    } else {
        inicjujWszystkie();
    }
}
