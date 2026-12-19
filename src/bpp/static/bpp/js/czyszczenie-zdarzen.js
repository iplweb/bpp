// Czyszczenie danych osobowych ze zdarzeń Sentry wysyłanych z przeglądarki.
//
// Odpowiednik `KONFIGURACJA_PII` i `zamaz_pola_wrazliwe` z `bpp/sentry_config.py`:
// tamte działają w procesie serwera i zdarzeń z przeglądarki nie widzą.
// Zmieniając reguły tam, zmień je też tutaj.
//
// Czyścimy: adresy URL (wartości parametrów, fragment, tokeny w ścieżce),
// pola wrażliwe po NAZWIE klucza oraz e-maile, IP, PESEL, numery kont i kart,
// tokeny po WARTOŚCI. Nazwy parametrów zostają — pomagają w diagnozie.
//
// Nie ruszamy kodu, nazw funkcji, wersji SDK ani User-Agenta (reguła IP
// cięłaby numer wersji przeglądarki).

export const ZAMAZANE = "********";

const MAKS_GLEBOKOSC = 8;

// Wzorce niżej są w najgorszym razie kwadratowe: na 50 KB tekstu bez odstępów
// zablokowałyby stronę na kilka sekund. Dłuższe teksty ucinamy.
const MAKS_DLUGOSC = 4000;

function utnij(tekst) {
    if (tekst.length <= MAKS_DLUGOSC) {
        return tekst;
    }
    // Ogon do ostatniego odstępu też odpada, żeby nie zostało pół e-maila albo
    // PESEL-u, którego wzorzec już nie rozpozna.
    const poczatek = tekst.slice(0, MAKS_DLUGOSC);
    const odstep = poczatek.lastIndexOf(" ");
    return (
        poczatek.slice(0, Math.max(odstep, MAKS_DLUGOSC - 200)) + " …[ucięto]"
    );
}

// Dokładne nazwy (małe litery) — za krótkie, by szukać ich jako podciągu.
const POLA_DOKLADNE = new Set([
    "pw", "auth", "code", "ott", "sid", "session", "ip", "ip_address",
    "remote_addr", "email", "username", "login", "q", "query", "body",
]);
const POLA_PODCIAG =
    /passw|passphrase|haslo|hasło|secret|token|authoriz|authentic|api[_-]?key|cookie|sessionid|csrf|xsrf|pesel|credential|private_?key|code_?verifier/i;

// Klucze, których wartość jest adresem URL (także względnym).
const POLA_URL = new Set([
    "url", "from", "to", "href", "referer", "referrer", "src", "action",
]);

// Segmenty ścieżki będące tokenem: token Django (reset hasła), długi hex, UUID.
const TOKEN_W_SCIEZCE =
    /\/(?:[0-9a-z]{1,13}-[0-9a-f]{20,}|[0-9a-f]{32,}|[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}|[A-Za-z0-9_=-]{48,})(?=[/?#\s"'<>]|$)/gi;

const PARAMETR = /([?&#])([\w.\-[\]%]+)=([^&#\s"'<>]*)/g;

const REGULY = [
    [/-----BEGIN [A-Z ]*-----[\s\S]*?(?:-----END [A-Z ]*-----|$)/g, "[pemkey]"],
    [/\b(Bearer|Basic|Token)\s+[A-Za-z0-9._~+/=-]{8,}/gi, "$1 [token]"],
    // JWT bez słowa „Bearer”.
    [/\beyJ[\w-]{8,}\.[\w-]+\.[\w-]*/g, "[token]"],
    // Hasło w URL-u: https://uzytkownik:haslo@host
    [/([a-z][a-z0-9+.-]*:\/\/)[^\s/@"'<>]+@/gi, "$1[auth]@"],
    [/[^\s@"'<>()[\]{},;:=/\\]+(?:@|%40)[\p{L}0-9-]+(?:\.[\p{L}0-9-]+)+/giu, "[email]"],
    // IBAN i polski NRB, także w grupach ze spacjami.
    [/\b(?:PL ?)?\d{2}(?: ?\d{4}){6}\b/gi, "[nrb]"],
    [/\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b/g, "[iban]"],
    [/\b(?:\d{1,3}\.){3}\d{1,3}\b/g, "[ip]"],
    // IPv6 pełny albo skrócony („::”); co najmniej 2 grupy, żeby nie łapać
    // godzin (12:30:45 nie ma ośmiu grup ani „::”).
    [/(?<![\w:])(?:[0-9a-f]{1,4}:){7}[0-9a-f]{1,4}(?![\w:])/gi, "[ip]"],
    [/(?<![\w:])(?:[0-9a-f]{1,4}:){1,6}(?::[0-9a-f]{1,4}){1,6}(?![\w:])/gi, "[ip]"],
    [/\b\d{11}\b/g, "[pesel]"],
];

function luhn(cyfry) {
    let suma = 0;
    for (let i = 0; i < cyfry.length; i++) {
        let c = Number(cyfry[cyfry.length - 1 - i]);
        if (i % 2 === 1) {
            c = c * 2 > 9 ? c * 2 - 9 : c * 2;
        }
        suma += c;
    }
    return suma % 10 === 0;
}

function zamazKarty(tekst) {
    // ORCID (0000-0002-1825-0097) też ma 16 cyfr — w grupach z „-” i prefiksem
    // 0000 nie jest numerem karty (żadna sieć nie zaczyna się od 0).
    return tekst.replace(/\b[1-9](?:[ -]?\d){12,18}\b/g, (m) => {
        // ISBN-13 to 13 cyfr z prefiksem 978/979 — identyfikator publikacji.
        const cyfry = m.replace(/\D/g, "");
        if (/^97[89]\d{10}$/.test(cyfry)) {
            return m;
        }
        return luhn(cyfry) ? "[karta]" : m;
    });
}

function zamazAdresy(tekst) {
    return tekst
        .replace(PARAMETR, `$1$2=${ZAMAZANE}`)
        .replace(TOKEN_W_SCIEZCE, `/${ZAMAZANE}`);
}

export function wyczyscTekst(tekst) {
    if (typeof tekst !== "string" || !tekst) {
        return tekst;
    }
    let wynik = zamazAdresy(utnij(tekst));
    for (const [wzorzec, zamiennik] of REGULY) {
        wynik = wynik.replace(wzorzec, zamiennik);
    }
    return zamazKarty(wynik);
}

// Dla adresów: dodatkowo cały fragment i query bez „=” (np. `?kowalski`).
export function wyczyscUrl(url) {
    if (typeof url !== "string" || !url) {
        return url;
    }
    if (/^(?:data|blob|javascript):/i.test(url)) {
        return url.slice(0, url.indexOf(":") + 1) + ZAMAZANE;
    }
    const bezFragmentu = utnij(url).split("#")[0];
    const i = bezFragmentu.indexOf("?");
    const sciezka = i < 0 ? bezFragmentu : bezFragmentu.slice(0, i);
    const query =
        i < 0
            ? ""
            : "?" +
              bezFragmentu
                  .slice(i + 1)
                  .split("&")
                  .map((para) =>
                      para.includes("=")
                          ? `${para.slice(0, para.indexOf("="))}=${ZAMAZANE}`
                          : para && ZAMAZANE,
                  )
                  .join("&");
    return wyczyscTekst(sciezka + query);
}

// Adres pliku w ramce stosu: czyścimy query i tokeny, ale nie po wartości —
// tak samo jak Relay na serwerze nie rusza `$frame.filename`.
function wyczyscSciezkePliku(url) {
    if (typeof url !== "string") {
        return url;
    }
    return zamazAdresy(utnij(url).split("#")[0])
        .replace(/\?[^=]*$/, `?${ZAMAZANE}`)
        .replace(/([a-z][a-z0-9+.-]*:\/\/)[^\s/@]+@/gi, "$1[auth]@");
}

function czyPoleWrazliwe(klucz) {
    return POLA_DOKLADNE.has(klucz.toLowerCase()) || POLA_PODCIAG.test(klucz);
}

export function wyczyscWartosc(wartosc, glebokosc = 0) {
    if (typeof wartosc === "string") {
        return wyczyscTekst(wartosc);
    }
    if (typeof wartosc === "number") {
        // PESEL/karta zapisane jako liczba; mniejsze liczby zostają liczbami.
        const czysty = wyczyscTekst(String(wartosc));
        return czysty === String(wartosc) ? wartosc : czysty;
    }
    if (wartosc === null || typeof wartosc !== "object") {
        return wartosc;
    }
    if (glebokosc >= MAKS_GLEBOKOSC) {
        return ZAMAZANE;
    }
    if (Array.isArray(wartosc)) {
        return wartosc.map((w) => wyczyscWartosc(w, glebokosc + 1));
    }
    const wynik = {};
    for (const [klucz, w] of Object.entries(wartosc)) {
        if (czyPoleWrazliwe(klucz)) {
            wynik[klucz] = ZAMAZANE;
        } else if (POLA_URL.has(klucz.toLowerCase()) && typeof w === "string") {
            wynik[klucz] = wyczyscUrl(w);
        } else {
            wynik[klucz] = wyczyscWartosc(w, glebokosc + 1);
        }
    }
    return wynik;
}

function wyczyscRequest(request) {
    const naglowki = {};
    for (const [nazwa, w] of Object.entries(request.headers || {})) {
        const mala = nazwa.toLowerCase();
        if (mala === "referer") {
            naglowki[nazwa] = wyczyscUrl(w);
        } else if (mala === "user-agent") {
            naglowki[nazwa] = w;
        }
    }
    // Biała lista: ciasteczka, treść żądania, query_string i env odpadają.
    return { url: wyczyscUrl(request.url), headers: naglowki };
}

function wyczyscRamke(ramka) {
    const wynik = { ...ramka };
    for (const pole of ["filename", "abs_path"]) {
        if (pole in wynik) {
            wynik[pole] = wyczyscSciezkePliku(wynik[pole]);
        }
    }
    // Skrypt inline = treść naszej strony HTML, a w niej dane użytkownika.
    for (const pole of ["vars", "context_line", "pre_context", "post_context"]) {
        delete wynik[pole];
    }
    return wynik;
}

function wyczyscWyjatek(wyjatek) {
    const wynik = { ...wyjatek, value: wyczyscTekst(wyjatek.value) };
    if (wyjatek.mechanism && wyjatek.mechanism.data) {
        wynik.mechanism = {
            ...wyjatek.mechanism,
            data: wyczyscWartosc(wyjatek.mechanism.data),
        };
    }
    if (wyjatek.stacktrace && Array.isArray(wyjatek.stacktrace.frames)) {
        wynik.stacktrace = {
            ...wyjatek.stacktrace,
            frames: wyjatek.stacktrace.frames.map(wyczyscRamke),
        };
    }
    return wynik;
}

function wyczyscBreadcrumb(b) {
    const wynik = { ...b };
    if (typeof b.message === "string") {
        // Opis klikniętego elementu: wartości atrybutów (title, alt,
        // aria-label…) to treść strony, np. nazwisko autora.
        wynik.message = wyczyscTekst(
            (b.category || "").startsWith("ui.")
                ? b.message.replace(/\[([\w-]+)="[^"]*"\]/g, "[$1]")
                : b.message,
        );
    }
    if (b.data) {
        wynik.data = wyczyscWartosc(b.data);
    }
    return wynik;
}

export function wyczyscZdarzenie(event) {
    const wynik = { ...event };
    delete wynik.user;
    delete wynik.server_name;

    if (event.request) {
        wynik.request = wyczyscRequest(event.request);
    }
    if (typeof event.message === "string") {
        wynik.message = wyczyscTekst(event.message);
    }
    if (typeof event.transaction === "string") {
        wynik.transaction = wyczyscUrl(event.transaction);
    }
    for (const pole of ["logentry", "extra", "tags", "fingerprint"]) {
        if (event[pole]) {
            wynik[pole] = wyczyscWartosc(event[pole]);
        }
    }
    if (event.contexts) {
        // `trace` to same identyfikatory SDK.
        const { trace, ...reszta } = event.contexts;
        wynik.contexts = wyczyscWartosc(reszta);
        if (trace) {
            wynik.contexts.trace = trace;
        }
    }
    if (event.exception && Array.isArray(event.exception.values)) {
        wynik.exception = {
            ...event.exception,
            values: event.exception.values.map(wyczyscWyjatek),
        };
    }
    if (Array.isArray(event.breadcrumbs)) {
        wynik.breadcrumbs = event.breadcrumbs.map(wyczyscBreadcrumb);
    }
    return wynik;
}

// Gdy czyszczenie zawiedzie: nie wolno wysłać surowego zdarzenia (inaczej niż
// na serwerze nie ma tu drugiej warstwy), ale zgubienie go ukryłoby awarię.
// Zostaje to, co nie może zawierać danych osobowych.
export function zdarzenieAwaryjne(event) {
    const wyjatki = (event && event.exception && event.exception.values) || [];
    return {
        event_id: event.event_id,
        timestamp: event.timestamp,
        platform: event.platform,
        level: event.level,
        environment: event.environment,
        release: event.release,
        tags: { bpp_pii: "blad" },
        exception: {
            values: wyjatki.map((w) => ({
                type: w && typeof w.type === "string" ? w.type : "Error",
                value: ZAMAZANE,
            })),
        },
    };
}
