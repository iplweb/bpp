// Czyszczenie danych osobowych ze zdarzeń z przeglądarki — odpowiednik
// src/bpp/tests/test_sentry_dane_osobowe.py (tam czyści Relay na serwerze).
import { describe, test, expect } from "vitest";
import {
    ZAMAZANE,
    wyczyscTekst,
    wyczyscUrl,
    wyczyscWartosc,
    wyczyscZdarzenie,
    zdarzenieAwaryjne,
} from "../../src/bpp/static/bpp/js/czyszczenie-zdarzen.js";

describe("dane osobowe po wartości znikają", () => {
    test.each([
        ["jan.kowalski@example.com", "[email]"],
        ["zażółć@uczelnia.edu.pl", "[email]"],
        ["192.168.10.20", "[ip]"],
        ["2001:0db8:85a3:0000:0000:8a2e:0370:7334", "[ip]"],
        ["2001:db8::1", "[ip]"],
        ["44051401359", "[pesel]"],
        ["PL61 1090 1014 0000 0712 1981 2874", "[nrb]"],
        ["61109010140000071219812874", "[nrb]"],
        ["DE89370400440532013000", "[iban]"],
        ["4111 1111 1111 1111", "[karta]"],
        ["Bearer abcdefghijkl.123", "[token]"],
        ["eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abc", "[token]"],
        ["https://jan:tajne@example.com/x", "[auth]"],
        ["-----BEGIN PRIVATE KEY-----\nMIIE\n-----END PRIVATE KEY-----", "[pemkey]"],
    ])("%s", (dane, znacznik) => {
        const wynik = wyczyscTekst(`błąd: ${dane} koniec`);
        expect(wynik).toContain(znacznik);
        expect(wynik).not.toContain(dane);
        expect(wynik).toMatch(/^błąd: .* koniec$/s);
    });
});

describe("identyfikatory i zwykły tekst zostają nietknięte", () => {
    test.each([
        "0000-0002-1825-0097",
        "https://orcid.org/0000-0002-1825-0097",
        "10.1016/j.cell.2020.01.001",
        "978-83-01-00000-1",
        "9788301000001",
        "1234-5678",
        "5e70918b878c28a04737de51",
        "Cannot read properties of undefined (reading 'x')",
        "o 12:30:45",
        "HTTP 500 dla 123456",
    ])("%s", (tekst) => {
        expect(wyczyscTekst(tekst)).toBe(tekst);
    });
});

describe("bardzo długi tekst nie blokuje strony", () => {
    test.each(["a", "1", "PL12", "ab+", "?a", "1.", "eyJ"])("„%s” × 50 KB", (kawalek) => {
        const tekst = kawalek.repeat(50000 / kawalek.length);
        const start = performance.now();
        wyczyscTekst(tekst);
        wyczyscUrl(tekst);
        expect(performance.now() - start).toBeLessThan(1000);
    });

    test("e-mail na granicy ucięcia nie zostaje w połowie", () => {
        const tekst = "x ".repeat(1995) + "jan.kowalski@example.com " + "y ".repeat(500);
        expect(wyczyscTekst(tekst)).not.toContain("kowalski");
    });
});

describe("adresy URL", () => {
    test("wartości parametrów i fragment znikają, nazwy zostają", () => {
        expect(wyczyscUrl("https://b.pl/szukaj/?q=Kowalski&strona=2#sekcja")).toBe(
            `https://b.pl/szukaj/?q=${ZAMAZANE}&strona=${ZAMAZANE}`,
        );
    });

    test("query bez „=” i adres względny", () => {
        expect(wyczyscUrl("/szukaj/?kowalski")).toBe(`/szukaj/?${ZAMAZANE}`);
    });

    test.each([
        "/reset/MQ/cabc12-0123456789abcdef0123456789abcdef/",
        "/zgloszenie/3f2504e0-4f89-41d3-9a0c-0305e82c3301/",
        "/x/0123456789abcdef0123456789abcdef",
    ])("token w ścieżce: %s", (url) => {
        const wynik = wyczyscUrl(url);
        expect(wynik).toContain(ZAMAZANE);
        expect(wynik).not.toContain("0123456789abcdef");
        expect(wynik).not.toContain("3f2504e0");
    });

    test("zwykła ścieżka zostaje", () => {
        const url = "https://b.pl/bpp/rekord/wydawnictwo-ciagle-1234/";
        expect(wyczyscUrl(url)).toBe(url);
    });

    test("URL wewnątrz komunikatu", () => {
        const wynik = wyczyscTekst("Failed: https://b.pl/a/?code=sekret#access_token=abc");
        expect(wynik).not.toContain("sekret");
        expect(wynik).not.toContain("=abc");
    });

    test("data: nie wynosi treści", () => {
        expect(wyczyscUrl("data:text/plain,tajne")).toBe(`data:${ZAMAZANE}`);
    });
});

describe("pola wrażliwe po nazwie", () => {
    // Nazwy w jednym napisie — skanery sekretów (GitGuardian) biorą to, co stoi
    // po słowie „password” (wartość albo kolejny napis), za hasło.
    const NAZWY = "csrfmiddlewaretoken haslo_do_pliku code Set-Cookie password";
    test.each(NAZWY.split(" "))(
        "%s zamazane także w zagnieżdżeniu",
        (nazwa) => {
            const dane = { a: [Object.fromEntries([[nazwa, "x"]])] };
            expect(wyczyscWartosc(dane).a[0][nazwa]).toBe(ZAMAZANE);
        },
    );

    test("status_code zostaje", () => {
        expect(wyczyscWartosc({ status_code: 500 })).toEqual({ status_code: 500 });
    });

    test("PESEL zapisany jako liczba", () => {
        expect(wyczyscWartosc({ x: 44051401359 })).toEqual({ x: "[pesel]" });
    });
});

describe("całe zdarzenie", () => {
    const zdarzenie = () => ({
        event_id: "a".repeat(32),
        release: "202611.1409",
        user: { ip_address: "{{auto}}", email: "j@example.com" },
        message: "j@example.com",
        request: {
            url: "https://b.pl/?q=Kowalski",
            cookies: { sessionid: "tajne" },
            data: "tajne",
            headers: {
                Referer: "https://b.pl/?kod=tajne",
                Cookie: "tajne",
                "User-Agent": "Mozilla/5.0 Chrome/120.0.0.0",
            },
        },
        exception: {
            values: [
                {
                    type: "TypeError",
                    value: "zły adres j@example.com",
                    stacktrace: {
                        frames: [
                            {
                                filename: "https://b.pl/static/a.js?t=tajne",
                                function: "f",
                                lineno: 7,
                                context_line: "var x = 'j@example.com'",
                            },
                        ],
                    },
                },
            ],
        },
        breadcrumbs: [
            { category: "ui.click", message: 'a.btn[title="Kowalski Jan"]' },
            { category: "xhr", data: { url: "/a/?q=Kowalski", status_code: 500 } },
            { category: "navigation", data: { from: "/?q=Kowalski", to: "/b" } },
        ],
        contexts: { trace: { trace_id: "1".repeat(32) } },
        extra: { __serialized__: { email: "j@example.com" } },
    });

    test("nic wrażliwego nie wychodzi, diagnostyka zostaje", () => {
        const wynik = wyczyscZdarzenie(zdarzenie());
        const json = JSON.stringify(wynik);
        for (const zle of ["j@example.com", "Kowalski", "tajne", "cookies", "ip_address"]) {
            expect(json).not.toContain(zle);
        }
        expect(wynik.release).toBe("202611.1409");
        expect(wynik.contexts.trace.trace_id).toBe("1".repeat(32));
        expect(wynik.request.headers["User-Agent"]).toContain("Chrome/120.0.0.0");
        expect(wynik.exception.values[0].stacktrace.frames[0]).toMatchObject({
            function: "f",
            lineno: 7,
        });
        expect(wynik.breadcrumbs[0].message).toBe("a.btn[title]");
        expect(wynik.breadcrumbs[1].data.status_code).toBe(500);
    });

    test("nie zmienia oryginału", () => {
        const e = zdarzenie();
        wyczyscZdarzenie(e);
        expect(e).toEqual(zdarzenie());
    });

    test("zdarzenie awaryjne niesie tylko typ wyjątku", () => {
        const wynik = zdarzenieAwaryjne(zdarzenie());
        expect(JSON.stringify(wynik)).not.toMatch(/example|Kowalski|tajne/);
        expect(wynik.exception.values[0].type).toBe("TypeError");
        expect(wynik.tags).toEqual({ bpp_pii: "blad" });
    });
});
