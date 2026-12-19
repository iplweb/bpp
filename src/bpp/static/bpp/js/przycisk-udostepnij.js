// Przycisk „Udostępnij” na publicznej stronie pracy i autora
// (szablon: browse/_przycisk_udostepnij.html).
//
// Gdzie jest Web Share API (głównie telefony) — klik otwiera natywne menu
// udostępniania systemu. Gdzie go nie ma (komputer) — klik rozwija małe menu:
// „Kopiuj link” i „Wyślij mailem”.

import { _, wstaw } from "./tlumacz.js";

const CZAS_KOMUNIKATU_MS = 3000;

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
// z tekstem, zaznaczamy je i próbujemy execCommand("copy"). Zwraca, czy
// kopiowanie się udało — jeśli nie, tekst zostaje zaznaczony do Ctrl+C.
function kopiujZapasowo(pole, tekst) {
    pole.value = tekst;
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

// Opis bibliograficzny jako jeden wiersz czystego tekstu.
export function normalizujOpis(tekst) {
    return (tekst || "").replace(/\s+/g, " ").trim();
}

// BibTeX z tego samego endpointu, co „Eksport cytowania” → „Pokaż BibTeX”
// (/bpp/api/bibtex/<model>/<pk>/ → {"bibtex": "..."}).
export async function pobierzBibtex(url, pobierz = globalThis.fetch) {
    const odpowiedz = await pobierz(url, {
        headers: { Accept: "application/json" },
        credentials: "same-origin",
    });
    if (!odpowiedz.ok) {
        throw new Error(`Nie udało się pobrać BibTeX (HTTP ${odpowiedz.status})`);
    }
    const dane = await odpowiedz.json();
    if (!dane || typeof dane.bibtex !== "string") {
        throw new Error("Odpowiedź bez pola bibtex");
    }
    return dane.bibtex;
}

// Komunikat „Skopiowano” jako dymek (toast) w wyglądzie komunikatów Django
// (Foundation callout) — position: fixed, więc nie przesuwa układu strony.
// Kontener z aria-live istnieje od początku (pusty), żeby czytnik ekranu
// zauważył pojawienie się treści.
function kontenerKomunikatow(dokument) {
    let kontener = dokument.querySelector(".udostepnij-toast");
    if (!kontener) {
        kontener = dokument.createElement("div");
        kontener.className = "udostepnij-toast";
        kontener.setAttribute("role", "status");
        kontener.setAttribute("aria-live", "polite");
        dokument.body.appendChild(kontener);
    }
    return kontener;
}

let zegarKomunikatu = null;

export function pokazKomunikat(tekst, rodzaj = "success", dokument = document) {
    const kontener = kontenerKomunikatow(dokument);
    const dymek = dokument.createElement("div");
    dymek.className = `callout ${rodzaj} udostepnij-toast__dymek`;
    dymek.textContent = tekst;
    kontener.replaceChildren(dymek);
    clearTimeout(zegarKomunikatu);
    zegarKomunikatu = setTimeout(() => {
        kontener.replaceChildren();
    }, CZAS_KOMUNIKATU_MS);
    return dymek;
}

export function inicjujPrzycisk(kontener, opcje = {}) {
    const nawigator = opcje.nawigator || navigator;
    const pobierz = opcje.pobierz || globalThis.fetch;
    const przycisk = kontener.querySelector(".udostepnij__przycisk");
    const menu = kontener.querySelector(".udostepnij__menu");
    const pole = kontener.querySelector(".udostepnij__pole");
    const mail = kontener.querySelector('[data-akcja="mail"]');
    const systemowe = kontener.querySelector('[data-akcja="systemowe"]');
    if (!przycisk || !menu) return;

    // Strona pracy: przycisk zawsze otwiera menu (są w nim też opcje
    // cytowania), a systemowe udostępnianie to jedna z pozycji.
    const zawszeMenu = kontener.hasAttribute("data-zawsze-menu");
    const natywne = czyNatywneUdostepnianie(nawigator);
    if (systemowe) systemowe.closest("li").hidden = !natywne;

    const pozycje = () =>
        Array.from(menu.querySelectorAll('[role="menuitem"]')).filter(
            (el) => !el.closest("[hidden]"),
        );
    // Kontener na dymek od razu, żeby aria-live działało przy pierwszym użyciu.
    kontenerKomunikatow(document);

    let bibtex = null; // Promise z treścią BibTeX (pobierana raz)
    function bibtexRaz() {
        if (!bibtex) {
            bibtex = pobierzBibtex(kontener.dataset.bibtexUrl, pobierz);
            // Błąd nie zostaje w pamięci — kolejna próba pobierze od nowa.
            bibtex.catch(() => {
                bibtex = null;
            });
        }
        return bibtex;
    }

    // Fokus na pierwszą pozycję tylko przy otwarciu z klawiatury (jak w
    // menu WAI-ARIA); po kliknięciu myszą menu wygląda jak podmenu paska —
    // bez podświetlonej pozycji.
    function otworz(zKlawiatury = true) {
        const adres = adresDoUdostepnienia(kontener);
        if (mail) mail.href = zbudujMailto(tytulDoUdostepnienia(kontener), adres);
        if (pole) pole.hidden = true;
        menu.hidden = false;
        kontener.classList.add("udostepnij--otwarte");
        przycisk.setAttribute("aria-expanded", "true");
        const pierwsza = pozycje()[0];
        if (zKlawiatury && pierwsza) pierwsza.focus();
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

    // Kopiuje tekst (albo Promise z tekstem) i mówi w dymku, CO skopiowano.
    async function kopiujDoSchowka(tekstLubObietnica, coSkopiowano) {
        let tekst;
        try {
            tekst = await tekstLubObietnica;
        } catch (blad) {
            console.error(blad);
            pokazKomunikat(
                wstaw(_("Nie udało się skopiować: %(co)s"), { co: coSkopiowano }),
                "alert",
            );
            return;
        }
        if (nawigator.clipboard && window.isSecureContext) {
            try {
                await nawigator.clipboard.writeText(tekst);
                zamknij(true);
                pokazKomunikat(wstaw(_("Skopiowano %(co)s"), { co: coSkopiowano }));
                return;
            } catch (blad) {
                console.warn("Schowek niedostępny, zaznaczam tekst", blad);
            }
        }
        if (pole && kopiujZapasowo(pole, tekst)) {
            zamknij(true);
            pokazKomunikat(wstaw(_("Skopiowano %(co)s"), { co: coSkopiowano }));
        } else {
            pokazKomunikat(_("Tekst zaznaczony — skopiuj go (Ctrl+C)"), "warning");
        }
    }

    const akcje = {
        kopiuj: () => kopiujDoSchowka(adresDoUdostepnienia(kontener), _("link")),
        "kopiuj-opis": () =>
            kopiujDoSchowka(
                normalizujOpis(kontener.dataset.opis),
                _("opis bibliograficzny"),
            ),
        "kopiuj-bibtex": () => kopiujDoSchowka(bibtexRaz(), "BibTeX"),
        systemowe: () => {
            zamknij(false);
            udostepnijNatywnie();
        },
    };

    menu.addEventListener("click", (zdarzenie) => {
        const pozycja = zdarzenie.target.closest("[data-akcja]");
        if (!pozycja) return;
        const akcja = akcje[pozycja.dataset.akcja];
        if (akcja) {
            zdarzenie.preventDefault();
            akcja();
        } else {
            // „Wyślij mailem” — zwykły link mailto; menu nie jest już potrzebne.
            zamknij(false);
        }
    });

    przycisk.addEventListener("click", (zdarzenie) => {
        if (natywne && !zawszeMenu) {
            udostepnijNatywnie();
        } else if (menu.hidden) {
            // detail === 0: „klik” wywołany Enterem/Spacją, nie myszą.
            otworz(zdarzenie.detail === 0);
            // BibTeX pobieramy już przy otwarciu — przy kliknięciu w pozycję
            // jest zwykle gotowy (krócej czeka się na dymek).
            if (kontener.dataset.bibtexUrl) {
                // Błąd pokażemy dopiero, gdy ktoś wybierze „Kopiuj BibTeX”.
                bibtexRaz().catch((blad) =>
                    console.debug("BibTeX: pobranie z wyprzedzeniem nieudane", blad),
                );
            }
        } else {
            zamknij(false);
        }
    });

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
        if (zdarzenie.key !== "ArrowDown") return;
        zdarzenie.preventDefault();
        if (!menu.hidden) {
            // Menu otwarte myszą — strzałka przenosi fokus do pozycji.
            const pierwsza = pozycje()[0];
            if (pierwsza) pierwsza.focus();
        } else if (natywne && !zawszeMenu) {
            udostepnijNatywnie();
        } else {
            otworz();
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
