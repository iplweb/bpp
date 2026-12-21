// Moduł motywów z konfiguracji: walidacja kontrastu i generowanie SCSS.
// Ostatnie testy kompilują prawdziwy motyw dart-sassem — tak samo, jak
// task Grunta `motywy` i konfigurator w przeglądarce.
import { describe, test, expect } from "vitest";
import { createRequire } from "node:module";
import * as sass from "sass";

const require = createRequire(import.meta.url);
const M = require("../../src/bpp/static/bpp/js/motyw-konfig.js");

const PEŁNY = {
    wersja: 1,
    nazwa: "uczelnia-x",
    opis: "Granatowy",
    kolor_naglowka: "#12203d",
    kolor_glowny: "#284fab",
    kolor_dodatkowy: "#b99a4b",
    tlo_strony: "szare",
    czcionka: "inter",
    rozmiar_tekstu: "wiekszy",
    naglowki: "pogrubione",
    ikony_w_menu: false,
    menu_zaokraglone: false,
    zaokraglenia: "male",
    przyciski_styl: "obrys",
    przyciski_kolory: "jednolite",
    cien_menu: "wyrazny",
};

const PIKSEL =
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=";

function kompiluj(konfig) {
    return sass.compileString(M.doScss(konfig), {
        loadPaths: ["src/bpp/static/scss", "node_modules/foundation-sites/scss"],
        style: "compressed",
        silenceDeprecations: ["global-builtin", "if-function", "import"],
        quietDeps: true,
    }).css;
}

describe("kontrast", () => {
    test("biały na czarnym to 21:1 (z dokładnością do kolorów Foundation)", () => {
        expect(M.kontrast("#ffffff", "#000000")).toBeCloseTo(21, 5);
    });

    test("tekst na tle: biały na ciemnym, czarny na jasnym", () => {
        expect(M.tekstNaTle("#12203d")).toBe("#fefefe");
        expect(M.tekstNaTle("#ffae00")).toBe("#0a0a0a");
    });

    test("przyciemnianie daje kolor czytelny na wszystkich tłach", () => {
        const tla = ["#fefefe", "#f1f5f9"];
        const wynik = M.przyciemnijDoKontrastu("#ffae00", tla);
        for (const t of tla) {
            expect(M.kontrast(wynik, t)).toBeGreaterThanOrEqual(4.5);
        }
    });
});

describe("waliduj", () => {
    test("pełny poprawny konfig nie ma błędów", () => {
        expect(M.waliduj(PEŁNY)).toEqual([]);
    });

    test("domyślne ustawienia są poprawne (poza nazwą)", () => {
        expect(M.waliduj({}, { bezNazwy: true })).toEqual([]);
    });

    test("za jasny kolor główny: błąd z poprawką, która przechodzi", () => {
        const bledy = M.waliduj({ ...PEŁNY, kolor_glowny: "#ffae00" });
        expect(bledy).toHaveLength(1);
        expect(bledy[0].pole).toBe("kolor_glowny");
        expect(
            M.waliduj({ ...PEŁNY, kolor_glowny: bledy[0].poprawka }),
        ).toEqual([]);
    });

    test.each([
        ["kolor_naglowka", "granat"],
        ["czcionka", "comic-sans"],
        ["ikony_w_menu", "tak"],
        ["nazwa", "Uczelnia X"],
        ["nieznane_pole", 1],
        ["wersja", 99],
    ])("odrzuca złą wartość pola %s", (pole, wartosc) => {
        const bledy = M.waliduj({ ...PEŁNY, [pole]: wartosc });
        expect(bledy.map((b) => b.pole)).toContain(pole);
    });
});

describe("czcionki", () => {
    test("czcionka z internetu: domyślnie z Bunny Fonts, @import na początku", () => {
        const scss = M.doScss({ ...PEŁNY, czcionka: "web:Lora" });
        const pierwszaRegula = scss.split("\n").find((l) => l && !l.startsWith("//"));
        expect(pierwszaRegula).toBe(
            '@import url("https://fonts.bunny.net/css?family=lora:400,600,700&display=swap");',
        );
    });

    test("Google Fonts i dwie różne czcionki w jednym adresie", () => {
        const w = M.wylicz({
            ...PEŁNY,
            czcionka: "web:Montserrat",
            czcionka_naglowkow: "web:Roboto Slab",
            zrodlo_czcionek: "google",
        });
        expect(w.czcionkiWebUrl).toBe(
            "https://fonts.googleapis.com/css?family=Montserrat:400,600,700|Roboto+Slab:400,600,700&display=swap",
        );
        expect(w.czcionkaNaglowkow.rodzina).toMatch(/^'Roboto Slab', Georgia/);
    });

    test("lokalna czcionka nie odpytuje internetu", () => {
        expect(M.wylicz(PEŁNY).czcionkiWebUrl).toBeNull();
    });

    test("własna czcionka z Google Fonts wymaga poprawnej nazwy", () => {
        const k = { ...PEŁNY, czcionka: M.WLASNA, czcionka_wlasna: "" };
        expect(M.waliduj(k).map((b) => b.pole)).toContain("czcionka_wlasna");
        const ok = { ...k, czcionka_wlasna: "Red Hat Display" };
        expect(M.waliduj(ok)).toEqual([]);
        expect(M.wylicz(ok).czcionkiWebUrl).toContain("red-hat-display");
    });

    test.each([
        ["Fira Code", true],
        ["  jetbrains   MONO ", true],
        ["Source Code Pro", true],
        ["Courier Prime", true],
        ["Inconsolata", true],
        ["VT323", true],
        ["Fira Sans", false],
        ["Encode Sans", false],
        ["Monoton", false],
        ["Lexend", false],
        ["Atkinson Hyperlegible Next", false],
    ])("czcionka o stałej szerokości: %s → %s", (nazwa, wynik) => {
        expect(M.czyCzcionkaStalejSzerokosci(nazwa)).toBe(wynik);
    });

    test("nowej czcionki o stałej szerokości nie wolno wybrać", () => {
        const k = { ...PEŁNY, czcionka: M.WLASNA, czcionka_wlasna: "Fira Code" };
        const bledy = M.waliduj(k);
        expect(bledy.map((b) => b.pole)).toEqual(["czcionka_wlasna"]);
        expect(bledy[0].komunikat).toContain("stałej szerokości");
        // Także jako czcionka nagłówków.
        const nagl = { ...PEŁNY, czcionka_naglowkow: M.WLASNA, czcionka_wlasna: "Roboto Mono" };
        expect(M.waliduj(nagl).map((b) => b.pole)).toEqual(["czcionka_wlasna"]);
    });

    test("motyw, który już ma taką czcionkę, ją zachowuje", () => {
        const k = { ...PEŁNY, czcionka: M.WLASNA, czcionka_wlasna: "Fira Code" };
        expect(M.waliduj(k, { dozwolonaCzcionkaStala: "fira  code" })).toEqual([]);
        // …ale nie może jej zamienić na inną o stałej szerokości.
        const inna = { ...k, czcionka_wlasna: "JetBrains Mono" };
        expect(M.waliduj(inna, { dozwolonaCzcionkaStala: "Fira Code" })).not.toEqual([]);
        // Przebudowa zatwierdzonych motywów (kompilator bez „Zastosuj”).
        expect(M.waliduj(inna, { bezSprawdzaniaCzcionkiStalej: true })).toEqual([]);
    });

    test("czcionki o zwiększonej czytelności są na liście i oznaczone", () => {
        for (const nazwa of ["Atkinson Hyperlegible Next", "Lexend", "Andika", "Inclusive Sans"]) {
            const c = M.CZCIONKI["web:" + nazwa];
            expect(c.czytelna).toBe(true);
            expect(M.waliduj({ ...PEŁNY, czcionka: "web:" + nazwa })).toEqual([]);
        }
    });
});

describe("obrazek tła", () => {
    test("dawne opcje UserWay w zapisanym konfigu są pomijane", () => {
        const stary = { ...PEŁNY, userway: false, kolor_userway: "#ffee88" };
        expect(M.waliduj(stary)).toEqual([]);
        expect(M.normalizuj(stary)).not.toHaveProperty("kolor_userway");
    });

    test("stary obrazek w konfigu = włączony przełącznik (FD#746)", () => {
        const stary = { ...PEŁNY, tlo_obraz: "data:image/png;base64,AAAA" };
        expect(M.waliduj(stary)).toEqual([]);
        const n = M.normalizuj(stary);
        expect(n).not.toHaveProperty("tlo_obraz");
        expect(n.tlo_obraz_pokaz).toBe(true);
        expect(M.normalizuj({ ...PEŁNY }).tlo_obraz_pokaz).toBe(false);
    });
});

describe("przyciski, komunikaty, kafle, logo", () => {
    test("różne kolory przycisków: każdy rodzaj z konfiguracji", () => {
        const w = M.wylicz({
            ...PEŁNY,
            przyciski_kolory: "kolorowe",
            kolor_przycisku_sukces: "#00aa00",
            kolor_przycisku_alert: "#990000",
        });
        expect(w.przyciski.success).toBe("#00aa00");
        expect(w.przyciski.alert).toBe("#990000");
        expect(w.przyciski.secondary).toBe(PEŁNY.kolor_dodatkowy);
    });

    test("tekst komunikatu czytelny na jego tle, także dla jasnego koloru", () => {
        const w = M.wylicz({ ...PEŁNY, kolor_komunikatu_ostrzezenie: "#ffee00" });
        for (const typ of Object.keys(w.komunikaty)) {
            const k = w.komunikaty[typ];
            expect(M.kontrast(k.tekst, k.tlo)).toBeGreaterThanOrEqual(4.5);
        }
    });

    test("kafle wypełnione i logo w kolorze napisów się kompilują", () => {
        const css = kompiluj({ ...PEŁNY, kafle_styl: "wypelnione", logo_bpp: "jak_napisy" });
        expect(css).toMatch(/\.uczelnia__tile\{background:#284fab/);
        expect(css).toContain("brightness(0) invert(1) !important");
    }, 30000);
});

describe("przyciski importera publikacji", () => {
    const ZAKRES = ":is(#importer-wizard,#author-edit-modal,#importer-publikacji-status)";

    test("domyślnie neutralny obrys w kolorze tekstu", () => {
        expect(M.normalizuj({}).importer_przyciski).toBe("obrys");
        const css = kompiluj(PEŁNY);
        expect(css).toContain(ZAKRES + " .button:not(.clear):not(.close-button){");
        expect(css).toMatch(/color:var\(--bpp-tekst, ?#[0-9a-f]+\)/);
        expect(css).toContain(ZAKRES + " .tile-card .tile-icon{");
    }, 30000);

    test("wypełnione: akcja główna na kolorze głównym z białym napisem", () => {
        const css = kompiluj({ ...PEŁNY, importer_przyciski: "wypelnione" });
        expect(css).toMatch(/background-color:var\(--tc-akcent-tlo, ?#284fab\)/);
        expect(css).not.toContain(ZAKRES + " .tile-card .tile-icon{");
    }, 30000);

    test("kolorowe: bez osobnych reguł dla importera", () => {
        const css = kompiluj({ ...PEŁNY, importer_przyciski: "kolorowe" });
        expect(css).not.toContain("#importer-wizard");
    }, 30000);
});

describe("przetworzCss — tryb ciemny i tło treści", () => {
    const CSS =
        '@import"x";a{color:#1779ba}body{background:#fefefe;color:#0a0a0a}' +
        ".card{background-color:white;border:1px solid #e6e6e6}" +
        ".button.warning{background-color:#ffae00;color:#0a0a0a}" +
        '.x{background:url("data:image/png;base64,white") white}' +
        ".top-bar .menu{background:#fff}" +
        "@media print{a{color:#000}}";

    test("podgląd jasny i pełne tło: bez zmian (poza BOM)", () => {
        expect(
            M.przetworzCss("\uFEFF" + CSS, { tryb_kolorow: "jasny" }, { trybPodgladu: "jasny" }),
        ).toBe(CSS);
    });

    test("jasny: jasny CSS + ciemne reguły tylko pod wyborem „Ciemny” (pigułka)", () => {
        const css = M.przetworzCss("\uFEFF" + CSS, { tryb_kolorow: "jasny" });
        expect(css.startsWith(CSS + "@media screen{")).toBe(true);
        expect(css).toContain(
            'html:where([data-tryb-kolorow="ciemny"]) body{background:#1a1a1a;color:#ececec}',
        );
        // Bez wyboru jasny także przy ciemnym systemie.
        expect(css).not.toContain("prefers-color-scheme");
        expect(css).not.toContain(':not([data-tryb-kolorow="jasny"])');
    });

    test("ciemny: ciemne reguły bez wyboru, „Jasny” z pigułki je wyłącza", () => {
        const css = M.przetworzCss(CSS, { tryb_kolorow: "ciemny" });
        expect(css.startsWith(CSS + "@media screen{")).toBe(true);
        expect(css).toContain(
            'html:where(:not([data-tryb-kolorow="jasny"])) body{background:#1a1a1a;color:#ececec}',
        );
        expect(css).not.toContain("prefers-color-scheme");
    });

    test("ciemny: jasne tła ciemne, ciemny tekst jasny, przycisk i wydruk bez zmian", () => {
        const css = M.przetworzCss(CSS, { tryb_kolorow: "ciemny" });
        expect(css).toContain("body{background:#1a1a1a;color:#ececec}");
        expect(css).toContain(".button.warning{background-color:#ffae00;color:#0a0a0a}");
        expect(css).toContain("@media print{a{color:#000}}");
        expect(css).toContain('url("data:image/png;base64,white")');
        expect(css.startsWith('@import"x";')).toBe(true);
    });

    test("ciemna kopia reguły ma tylko kolory — bez padding i innych właściwości", () => {
        // Kopia pod `html:where(…)` ma wyższą specyficzność niż oryginał;
        // powtórzony padding nadpisywał miejsce na strzałkę przy pozycjach menu
        // z podmenu (`.dropdown.menu > li.is-dropdown-submenu-parent > a`).
        const wejscie =
            ".top-bar .dropdown.menu>li>a{color:#2c3e50;font-weight:500;padding:10px 15px}" +
            ".dropdown.menu>li.is-dropdown-submenu-parent>a{padding-right:1.5rem}";
        const css = M.przetworzCss(wejscie, { tryb_kolorow: "jasny" });
        const ciemna = /html:where\(\[data-tryb-kolorow="ciemny"\]\) \.top-bar \.dropdown\.menu>li>a\{([^}]*)\}/.exec(css);
        expect(ciemna).not.toBeNull();
        expect(ciemna[1]).toMatch(/^color:#[0-9a-f]{6}$/);
        // Jasna wersja bez zmian, reguła bez kolorów nie ma ciemnej kopii.
        expect(css.startsWith(wejscie)).toBe(true);
        expect(css).not.toContain('"]) .dropdown.menu>li.is-dropdown-submenu-parent');
    });

    test("tekst w kolorze głównym zostaje w odcieniu, ale jaśnieje", () => {
        const css = M.przetworzCss(CSS, { tryb_kolorow: "ciemny" }, { trybPodgladu: "ciemny" });
        const kolor = /a\{color:(#[0-9a-f]{6})\}/.exec(css)[1];
        expect(M.kontrast(kolor, "#1a1a1a")).toBeGreaterThanOrEqual(4.5);
    });

    test("automatyczny: jasny CSS + wariant wg systemu i wymuszony przełącznikiem", () => {
        const css = M.przetworzCss(CSS, { tryb_kolorow: "automatyczny" });
        expect(css.startsWith(CSS)).toBe(true);
        const media = css.indexOf("@media screen and (prefers-color-scheme: dark){");
        const wymuszony = css.indexOf("@media screen{", media);
        expect(media).toBeGreaterThan(-1);
        expect(wymuszony).toBeGreaterThan(media);
        // Wg systemu — chyba że wybrano „Jasny”.
        expect(css.slice(media, wymuszony)).toContain(
            'html:where(:not([data-tryb-kolorow="jasny"])) body{background:#1a1a1a;color:#ececec}',
        );
        // Wymuszony „Ciemny” — bez warunku na system.
        expect(css.slice(wymuszony)).toContain(
            'html:where([data-tryb-kolorow="ciemny"]) body{background:#1a1a1a;color:#ececec}',
        );
        // Wydruk zostaje jasny: ciemne reguły tylko w `screen`.
        expect(css).not.toContain("@media (prefers-color-scheme: dark)");
    });

    test("automatyczny: selektory html/:root, listy z :not(a,b), klatki animacji", () => {
        const wejscie =
            "html{background:#fff}html.x .y,:root .z{color:#333}" +
            ".a:not(.b,.c){background:#fff}@keyframes k{from{background:#fff}}";
        const css = M.przetworzCss(wejscie, { tryb_kolorow: "automatyczny" });
        const K = 'html:where([data-tryb-kolorow="ciemny"])';
        expect(css).toContain(K + "{background:");
        expect(css).toContain(K + ".x .y," + K + " .z{color:");
        expect(css).toContain(K + " .a:not(.b,.c){background:");
        expect(css).not.toContain(K + " from");
    });

    test("podgląd konfiguratora z wymuszonym trybem — bez przełącznika", () => {
        const k = { tryb_kolorow: "automatyczny" };
        const ciemny = M.przetworzCss(CSS, k, { trybPodgladu: "ciemny" });
        expect(ciemny).toContain("body{background:#1a1a1a;color:#ececec}");
        expect(ciemny).not.toContain("data-tryb-kolorow");
        expect(M.przetworzCss(CSS, k, { trybPodgladu: "jasny" })).toBe(CSS);
    });

    test("zmienne --bpp-* (style spoza CSS motywu) tylko w wariancie ciemnym", () => {
        const jasny = M.przetworzCss(CSS, { tryb_kolorow: "jasny", tlo_tresci: "przezroczyste" });
        // Jasny: zmienne tylko pod wyborem „Ciemny”, nie w jasnym CSS.
        expect(jasny.indexOf("--bpp-tlo-pow")).toBeGreaterThan(jasny.indexOf("@media screen{"));
        expect(jasny).toContain('html:where([data-tryb-kolorow="ciemny"]){--bpp-tlo-pow:');
        const ciemny = M.przetworzCss(CSS, { tryb_kolorow: "ciemny" });
        const tlo = /--bpp-tlo-pow:(#[0-9a-f]{6})/.exec(ciemny)[1];
        const tekst = /--bpp-tekst:(#[0-9a-f]{6})/.exec(ciemny)[1];
        expect(M.kontrast(tekst, tlo)).toBeGreaterThanOrEqual(4.5);
        expect(ciemny).toMatch(/--bpp-akcent:#[0-9a-f]{6}/);
        // Automatyczny: definicje pod korzeniami przełącznika, nie w jasnym CSS.
        const auto = M.przetworzCss(CSS, { tryb_kolorow: "automatyczny" });
        const media = auto.indexOf("@media screen and (prefers-color-scheme: dark){");
        expect(auto.indexOf("--bpp-tlo-pow")).toBeGreaterThan(media);
        expect(auto).toContain('html:where([data-tryb-kolorow="ciemny"]){--bpp-tlo-pow:');
    });

    test("przezroczyste tło treści: karty tak, menu i body nie", () => {
        const css = M.przetworzCss(CSS, { tryb_kolorow: "jasny", tlo_tresci: "przezroczyste" });
        expect(css).toContain(".card{background-color:rgba(255,255,255,0)");
        expect(css).toContain(".top-bar .menu{background:#fff}");
        expect(css).toContain("body{background:#fefefe");
    });

    test("prawdziwy motyw w trybie automatycznym się kompiluje", () => {
        const k = { ...PEŁNY, tryb_kolorow: "automatyczny", tlo_tresci: "polprzezroczyste" };
        const css = M.przetworzCss(kompiluj(k), k);
        expect(css).toContain("@media screen and (prefers-color-scheme: dark){");
    }, 30000);
});

describe("pasek menu: napis i logo uczelni", () => {
    test("własny skrót zamiast „BPP”", () => {
        const css = kompiluj({ ...PEŁNY, napis_w_pasku: "wlasny", napis_wlasny: "Kaer Morhen" });
        expect(css).toContain(".top-bar .bpp-strona-glowna .bpp-napis{display:none}");
        expect(css).toContain('.top-bar .bpp-strona-glowna::after{content:"Kaer Morhen"');
    }, 30000);

    test.each(['a"b', "a\\b", "", "x".repeat(21), "<b>"])(
        "odrzuca niebezpieczny albo pusty skrót %j",
        (napis) => {
            const bledy = M.waliduj({ ...PEŁNY, napis_w_pasku: "wlasny", napis_wlasny: napis });
            expect(bledy.map((b) => b.pole)).toContain("napis_wlasny");
        },
    );

    test("logo uczelni na pasku: włączone pokazuje <img> z danych uczelni", () => {
        const css = kompiluj({ ...PEŁNY, logo_uczelni_na_pasku: true, logo_bpp: "ukryte" });
        expect(css).toContain(".top-bar .bpp-strona-glowna .bpp-logo-uczelni{display:inline-block}");
        expect(css).toContain(".top-bar .bpp-logo{display:none !important}");
        // Ciemny pasek (#12203d): wersja logo na ciemny pasek.
        expect(css).toContain(".top-bar .bpp-strona-glowna .bpp-logo-uczelni--tylko-jasny{display:none}");
    }, 30000);

    test("logo uczelni na pasku: wyłączone — bez reguł pokazujących", () => {
        const css = kompiluj({ ...PEŁNY, logo_uczelni_na_pasku: false });
        expect(css).not.toContain("bpp-logo-uczelni{display:inline-block}");
    }, 30000);

    test("stary konfig z obrazkiem logo (FD#746): logo włączone, obrazek pomijany", () => {
        const stary = { ...PEŁNY, logo_uczelni: PIKSEL, logo_uczelni_szerokosc: 70 };
        expect(M.normalizuj(stary).logo_uczelni_na_pasku).toBe(true);
        expect(M.normalizuj(stary).logo_uczelni).toBeUndefined();
        expect(M.waliduj(stary)).toEqual([]);
        expect(M.doScss(stary)).not.toContain("data:image");
    });

    test("tryb ciemny dokłada reguły logo na ciemnym pasku", () => {
        const css = M.przetworzCss("a{color:#000}", { tryb_kolorow: "ciemny", logo_uczelni_na_pasku: true });
        expect(css).toContain(" .top-bar .bpp-strona-glowna .bpp-logo-uczelni--sylwetka{filter:brightness(0) invert(1)}");
        const bez = M.przetworzCss("a{color:#000}", { tryb_kolorow: "ciemny" });
        expect(bez).not.toContain("bpp-logo-uczelni");
    });
});

describe("gotowe motywy i wykresy", () => {
    test("każdy gotowy motyw ma tylko znane pola", () => {
        for (const g of M.GOTOWE) {
            const nieznane = M.waliduj(g.konfig, { bezNazwy: true }).filter((b) =>
                b.komunikat.startsWith("Nieznane"),
            );
            expect(nieznane).toEqual([]);
        }
    });

    // Dotychczasowe motywy app-* odwzorowują stare kolory i część z nich
    // celowo nie spełnia wymogu kontrastu — tych nie sprawdzamy.
    const NOWE = M.GOTOWE.filter((g) => !g.klucz.startsWith("app-"));

    test("klucze gotowych motywów są unikalne", () => {
        const klucze = M.GOTOWE.map((g) => g.klucz);
        expect(new Set(klucze).size).toBe(klucze.length);
    });

    test.each(NOWE.map((g) => [g.klucz, g]))(
        "gotowy motyw %s przechodzi walidację (z kontrastem)",
        (klucz, g) => {
            expect(M.waliduj(g.konfig, { bezNazwy: true })).toEqual([]);
        },
    );

    test.each(NOWE.filter((g) => g.klucz !== "domyslny").map((g) => [g.klucz, g]))(
        "gotowy motyw %s nie dostaje stylu dotychczasowego i się kompiluje",
        (klucz, g) => {
            expect(g.konfig.kolor_naglowka).not.toBe("#e6e6e6");
            const css = M.przetworzCss(kompiluj(g.konfig), M.normalizuj(g.konfig));
            expect(css).toContain(".top-bar");
        },
        30000,
    );

    test("motywy dotychczasowe: jasne i kanciaste", () => {
        const zielony = M.GOTOWE.find((g) => g.klucz === "app-green");
        expect(zielony.konfig.tryb_kolorow).toBe("jasny");
        expect(zielony.konfig.zaokraglenia).toBe("brak");
    });

    test("za jasny kolor wykresów: błąd z poprawką 3:1", () => {
        const bledy = M.waliduj({ ...PEŁNY, kolor_wykresow: "#ffee99" });
        expect(bledy.map((b) => b.pole)).toEqual(["kolor_wykresow"]);
        expect(M.kontrast(bledy[0].poprawka, "#fefefe")).toBeGreaterThanOrEqual(3);
    });

    test("wykresy w kolorze z konfiguracji", () => {
        const css = kompiluj({ ...PEŁNY, kolor_wykresow: "#8a1538" });
        expect(css).toMatch(/\.autor-page__wykres-linia\{stroke:#8a1538\}/);
        expect(css).toContain("button:not(.close-button):not(.bpp-support-button):not(.autor-page__slupek)");
    }, 30000);
});

describe("doScss", () => {
    test("jednolite przyciski: wszystko w kolorze głównym poza alertem", () => {
        const w = M.wylicz(PEŁNY);
        expect(w.przyciski.secondary).toBe("#284fab");
        expect(w.przyciski.alert).not.toBe("#284fab");
    });

    test("napisy przycisków z obrysem są czytelne na tle strony", () => {
        const w = M.wylicz({ ...PEŁNY, przyciski_kolory: "kolorowe" });
        for (const kolor of Object.values(w.tekstyPrzyciskow)) {
            expect(M.kontrast(kolor, w.tlo)).toBeGreaterThanOrEqual(4.5);
        }
    });
});

describe("szerokość treści", () => {
    // max-width z pierwszej reguły o dokładnie takim selektorze, która go ustawia.
    function maxWidth(css, selektor) {
        const esc = selektor.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
        const re = new RegExp("(?:^|[{}])" + esc + "\\{([^}]*)\\}", "g");
        for (const m of css.matchAll(re)) {
            const w = m[1].match(/max-width:([^;]+)/);
            if (w) return w[1];
        }
        return undefined;
    }

    test("brak klucza (stary motyw) = standardowa 1200 px", () => {
        expect(M.normalizuj({}).szerokosc_tresci).toBe("standardowa");
        expect(M.doScss(PEŁNY)).not.toContain("$grid-container");
        const css = kompiluj(PEŁNY);
        // PEŁNY: tekst „większy” (100%), więc rem-calc(1200) = 75rem.
        expect(maxWidth(css, ".grid-container")).toBe("75rem");
        expect(maxWidth(css, ".row")).toBe("75rem");
        expect(maxWidth(css, "hr")).toBe("75rem");
        expect(maxWidth(css, ".reveal")).toBe("75rem");
    }, 30000);

    test("standardowa przy tekście 92%: też 1200 px", () => {
        const css = kompiluj({ ...PEŁNY, rozmiar_tekstu: "standardowy" });
        const rem = parseFloat(maxWidth(css, ".grid-container"));
        expect(rem * 16 * 0.92).toBeCloseTo(1200, 0);
    }, 30000);

    test.each([
        ["wiekszy", 1],
        ["standardowy", 0.92],
    ])("szeroka: 1600 px (tekst %s), modal bez zmian", (rozmiar, mnoznik) => {
        const konfig = { ...PEŁNY, rozmiar_tekstu: rozmiar, szerokosc_tresci: "szeroka" };
        expect(M.waliduj(konfig)).toEqual([]);
        const css = kompiluj(konfig);
        for (const selektor of [".grid-container", ".row", "hr"]) {
            const rem = parseFloat(maxWidth(css, selektor));
            expect(rem * 16 * mnoznik).toBeCloseTo(1600, 0);
        }
        expect(parseFloat(maxWidth(css, ".reveal")) * 16 * mnoznik).toBeCloseTo(1200, 0);
    }, 30000);

    test("szeroka: boczny margines rośnie z oknem, standardowa bez zmian", () => {
        const odstep = "max(.9375rem,2.5vw - max(0px, (100vw - 100rem) / 2))";
        const margines =
            "@media screen and (min-width: 64em){.grid-container:not(.full)" +
            `{padding-left:${odstep};padding-right:${odstep}}}`;
        // PEŁNY ma tekst „większy” (100%), więc 1600 px = 100 rem.
        expect(kompiluj({ ...PEŁNY, szerokosc_tresci: "szeroka" })).toContain(margines);
        const standardowa = kompiluj({ ...PEŁNY, szerokosc_tresci: "standardowa" });
        expect(standardowa).not.toContain("2.5vw");
    }, 60000);

    test("bez limitu nie jest już do wyboru", () => {
        expect(M.waliduj({ ...PEŁNY, szerokosc_tresci: "bez_limitu" })).not.toEqual([]);
    });

    test("nieznana wartość to błąd walidacji", () => {
        const bledy = M.waliduj({ ...PEŁNY, szerokosc_tresci: "ogromna" });
        expect(bledy.map((b) => b.pole)).toContain("szerokosc_tresci");
    });
});

describe("kompilacja SCSS", () => {
    test("domyślny konfig", () => {
        const css = kompiluj({});
        expect(css).toContain(".top-bar");
        expect(css).not.toContain("@font-face");
    }, 30000);

    test("pełny konfig: czcionka, brak ikon w menu, przyciski z obrysem", () => {
        const css = kompiluj(PEŁNY);
        expect(css).toContain("inter-600-latin-ext.woff2");
        expect(css).toMatch(/\.top-bar \[class\^=fi-\][^}]*display:none ?!important/);
        expect(css).toContain("background-color:rgba(0,0,0,0)");
    }, 30000);

    test("rogi, cień menu i obrazek tła", () => {
        const css = kompiluj({
            ...PEŁNY,
            zaokraglenia: "pigulka",
            tlo_obraz_pokaz: true,
            tlo_pozycja: "lewy-gorny",
        });
        // Adres pliku z danych uczelni podaje bare.html (FD#746).
        expect(css).toMatch(/html::after\{[^}]*background-image:var\(--bpp-grafika-w-tle, ?none\)/);
        expect(css).toContain("border-radius:999px !important");
        expect(css).toMatch(/nav\.sticky-header\{[^}]*box-shadow:0 3px 10px rgba\(0, ?0, ?0, ?0?\.2\)/);
        expect(css).toMatch(/html::after\{[^}]*background-position:left top/);
        expect(css).not.toContain("userway");
        // Rozmiar bazowy dla wielkości tekstu z panelu ułatwień dostępu.
        expect(css).toMatch(/--bpp-rozmiar-tekstu: ?100%/); // rozmiar_tekstu: "wiekszy"
    }, 30000);

    test.each([
        ["brak", "0"],
        ["male", ".375rem"],
        ["duze", ".75rem"],
        ["pigulka", ".75rem"],
    ])("rogi %s: zakładka „Pomoc” ma zawsze proste dolne rogi", (z, gora) => {
        const css = kompiluj({ ...PEŁNY, zaokraglenia: z });
        expect(css).toContain(
            ".bpp-support-button{border-radius:" + gora + " " + gora + " 0 0 !important}",
        );
        // Wybrane zaokrąglenie działa mimo `$global-radius: 6px` w _callouts.scss.
        expect(css).toContain("[class*=__card]{border-radius:" + gora + " !important}");
    }, 30000);

    test("pigułka: przycisk dzielony „Pokaż prace” zaokrąglony jako całość", () => {
        const css = kompiluj({ ...PEŁNY, zaokraglenia: "pigulka" });
        expect(css).toContain(".przycisk-prac{border-radius:999px}");
        // Potrojona klasa przebija `button:not(…):not(…):not(…)` (0,3,1).
        expect(css).toMatch(
            /\.przycisk-prac \.przycisk-prac__glowny\.przycisk-prac__glowny\.przycisk-prac__glowny\{border-top-right-radius:0 ?!important;border-bottom-right-radius:0 ?!important\}/,
        );
        expect(css).toMatch(
            /\.przycisk-prac \.przycisk-prac__strzalka\.przycisk-prac__strzalka\.przycisk-prac__strzalka\{border-top-left-radius:0 ?!important;border-bottom-left-radius:0 ?!important\}/,
        );
    }, 30000);

    test("menu na środku: siatka 1fr | menu | 1fr, pigułka nie przesuwa menu", () => {
        const css = kompiluj({ ...PEŁNY, menu_polozenie: "srodek" });
        expect(css).toMatch(
            /\.top-bar\{display:grid;grid-template-columns:1fr auto 1fr;align-items:center\}/,
        );
        expect(css).toMatch(/\.top-bar \.top-bar-left\{grid-column:2;/);
        expect(css).toMatch(
            /\.top-bar \.bpp-pigulka-miejsce\{grid-column:3;justify-self:end;margin-left:0\}/,
        );
        expect(kompiluj({ ...PEŁNY, menu_polozenie: "lewo" })).not.toContain(
            "grid-template-columns:1fr auto 1fr",
        );
    }, 30000);

    test("wspólny cień menu i okruszków: menu bez cienia, cień pod okruszkami", () => {
        const css = kompiluj(PEŁNY);
        expect(css).toContain("body:has(#breadcrumbs-wrapper) nav.sticky-header{box-shadow:none}");
        expect(css).toMatch(/#breadcrumbs-wrapper\{box-shadow:0 3px 10px rgba\(0, ?0, ?0, ?\.2\)\}/);
    }, 30000);

    test.each([
        ["ciagla", "solid"],
        ["przerywana", "dashed"],
        ["kropkowana", "dotted"],
    ])("okruszki połączone z menu: linia %s", (linia, css) => {
        const wynik = kompiluj({
            ...PEŁNY,
            okruszki_tlo: "jak_pasek",
            okruszki_linia: linia,
            okruszki_linia_kolor: "#aabbcc",
        });
        expect(wynik).toContain("#breadcrumbs-wrapper{border-top:1px " + css + " #abc}");
        // Osobny pasek — bez linii.
        expect(kompiluj({ ...PEŁNY, okruszki_linia: linia })).not.toContain("#breadcrumbs-wrapper{border-top:1px");
    }, 30000);

    test.each(["gradient", "3d", "miekkie"])("styl przycisków %s się kompiluje", (styl) => {
        expect(kompiluj({ ...PEŁNY, przyciski_styl: styl })).toContain(".button");
    }, 30000);

    test.each([
        ["gradient", "swiatlo"],
        ["gradient_jasny", "3d"],
        ["wypelnione", "3d"],
    ])("kafle %s z efektem %s się kompilują", (styl, efekt) => {
        const css = kompiluj({ ...PEŁNY, kafle_styl: styl, kafle_efekt: efekt });
        expect(css).toContain(".uczelnia__tile::before");
        expect(css).toContain("var(--mx, 50%)");
    }, 30000);

    test.each(["ziarno", "papier", "kreski"])("faktura kafli %s", (f) => {
        expect(kompiluj({ ...PEŁNY, kafle_faktura: f })).toContain(".uczelnia__tile::after");
    }, 30000);

    test.each(["cien", "cien_mocny", "blask", "blask_hover"])("kafle: %s, także z efektem 3D", (c) => {
        const css = kompiluj({
            ...PEŁNY,
            kafle_cien: c,
            kafle_efekt: "3d",
            kafle_blask_kolor: "#ff0000",
            kafle_swiatlo_kolor: "#00ff00",
        });
        expect(css).toContain(".uczelnia__tile");
        if (c.startsWith("blask")) expect(css).toMatch(/0 0 28px rgba\(255, ?0, ?0, ?0?\.75\)/);
        expect(css).toMatch(/rgba\(0, ?255, ?0, ?0?\.45\)/);
    }, 30000);

    // FD#635: strona renderuje wszystkie wersje liczników, CSS ukrywa
    // wszystkie poza wybraną.
    test.each(["karty", "kafle", "pasek", "zdanie", "duza", "pigulki"])(
        "liczniki w wersji %s: pozostałe wersje ukryte",
        (wersja) => {
            const css = kompiluj({ ...PEŁNY, liczniki_styl: wersja });
            ["karty", "kafle", "pasek", "zdanie", "duza", "pigulki"].forEach((w) => {
                const ukryta = new RegExp("\\.liczniki-" + w + "[,{][^}]*display:none");
                if (w === wersja) expect(css).not.toMatch(ukryta);
                else expect(css).toMatch(ukryta);
            });
        },
        30000,
    );

    test("liczniki: brak klucza = karty, zła wartość odrzucona", () => {
        expect(M.normalizuj({}).liczniki_styl).toBe("karty");
        expect(M.doScss(PEŁNY)).toContain('$cfg-liczniki-styl: "karty";');
        const bledy = M.waliduj({ ...PEŁNY, liczniki_styl: "<script>" });
        expect(bledy.map((b) => b.pole)).toContain("liczniki_styl");
    });

    test("menu bez strzałek przy rozwijanych pozycjach", () => {
        const bez = kompiluj({ ...PEŁNY, strzalki_w_menu: false });
        expect(bez).toContain(".top-bar .dropdown.menu>li>a::after");
        expect(kompiluj(PEŁNY)).not.toContain(".top-bar .dropdown.menu>li>a::after,");
    }, 30000);

    test("wielkie litery na przyciskach", () => {
        expect(kompiluj({ ...PEŁNY, przyciski_napisy: "wielkie" })).toContain("text-transform:uppercase");
    }, 30000);

    test.each(["pelne", "cien"])("styl przycisków %s się kompiluje", (styl) => {
        expect(kompiluj({ ...PEŁNY, przyciski_styl: styl })).toContain(".button");
    }, 30000);
});

describe("własny kolor tła strony", () => {
    test("trafia do $body-background", () => {
        const k = M.normalizuj({ tlo_strony: "wlasne", kolor_tla_strony: "#f5f1e8" });
        expect(M.doScss(k, {})).toContain("$body-background: #f5f1e8;");
    });

    test("za ciemne tło to błąd z jaśniejszą poprawką", () => {
        const k = M.normalizuj({ tlo_strony: "wlasne", kolor_tla_strony: "#333333" });
        const blad = M.waliduj(k, { bezNazwy: true }).find((b) => b.pole === "kolor_tla_strony");
        expect(blad).toBeTruthy();
        const poprawione = M.normalizuj({ ...k, kolor_tla_strony: blad.poprawka });
        expect(
            M.waliduj(poprawione, { bezNazwy: true }).some((b) => b.pole === "kolor_tla_strony"),
        ).toBe(false);
    });
});

describe("położenie menu i ukryta stopka", () => {
    test("menu na środku i ukryta stopka trafiają do SCSS", () => {
        const k = M.normalizuj({ menu_polozenie: "srodek", stopka_tlo: "ukryta" });
        const scss = M.doScss(k, {});
        expect(scss).toContain('$cfg-menu-polozenie: "srodek";');
        expect(scss).toContain("$cfg-stopka-ukryta: true;");
    });

    test("domyślnie menu do lewej, stopka widoczna", () => {
        const scss = M.doScss(M.normalizuj({}), {});
        expect(scss).toContain('$cfg-menu-polozenie: "lewo";');
        expect(scss).toContain("$cfg-stopka-ukryta: false;");
    });
});

describe("przełącznik języka", () => {
    const pole = (klucz) => M.SCHEMAT.find((p) => p.klucz === klucz);
    const WARIANTY = [
        "flaga_nad_kodem",
        "kod_w_ramce",
        "flaga_kod_w_ramce",
        "glob_kod",
        "segment",
        "nazwa",
        "dymki",
        "plakietka",
        "lista",
        "flaga_kod_kreska",
    ];

    test("dziesięć wariantów, domyślnie flaga nad kodem; flaga domyślnie brytyjska", () => {
        const p = pole("przelacznik_jezyka");
        expect(p.typ).toBe("wybor");
        expect(p.grupa).toBe("Menu");
        expect(p.opcje.map((o) => o[0])).toEqual(WARIANTY);
        expect(p.domyslnie).toBe("flaga_nad_kodem");
        const f = pole("flaga_angielska");
        expect(f.opcje.map((o) => o[0])).toEqual(["gb", "us", "gb-us"]);
        expect(f.domyslnie).toBe("gb");
        expect(M.DOMYSLNE.przelacznik_jezyka).toBe("flaga_nad_kodem");
        expect(M.DOMYSLNE.flaga_angielska).toBe("gb");
    });

    test("wybór flagi widać tylko przy wariantach z flagą", () => {
        const f = pole("flaga_angielska");
        expect(f.pokaz({ przelacznik_jezyka: "flaga_nad_kodem" })).toBe(true);
        expect(f.pokaz({ przelacznik_jezyka: "lista" })).toBe(true);
        expect(f.pokaz({ przelacznik_jezyka: "kod_w_ramce" })).toBe(false);
        expect(f.pokaz({ przelacznik_jezyka: "dymki" })).toBe(false);
    });

    test.each([
        ["przelacznik_jezyka", "11"],
        ["przelacznik_jezyka", 8],
        ["flaga_angielska", "au"],
    ])("odrzuca złą wartość %s = %s", (klucz, wartosc) => {
        const bledy = M.waliduj({ ...PEŁNY, [klucz]: wartosc });
        expect(bledy.map((b) => b.pole)).toContain(klucz);
    });

    test("zmienne SCSS: wariant i flaga; domyślne bez konfiguracji", () => {
        const scss = M.doScss(M.normalizuj({ przelacznik_jezyka: "lista", flaga_angielska: "gb-us" }), {});
        expect(scss).toContain('$cfg-przelacznik-jezyka: "lista";');
        expect(scss).toContain('$cfg-flaga-angielska: "gb-us";');
        const domyslny = M.doScss(M.normalizuj({}), {});
        expect(domyslny).toContain('$cfg-przelacznik-jezyka: "flaga_nad_kodem";');
        expect(domyslny).toContain('$cfg-flaga-angielska: "gb";');
        // Bez adresu czcionek (Grunt) — ścieżka względna z _przelacznik-jezyka.scss.
        expect(domyslny).not.toContain("$cfg-flagi-url");
    });

    test("adres flag obok adresu czcionek (konfigurator, serwis kompilatora)", () => {
        const scss = M.doScss(M.normalizuj({}), { czcionkiUrl: "/static/bpp/fonts" });
        expect(scss).toContain('$cfg-flagi-url: "/static/bpp/images/flagi";');
        // Zmienna przed importem motywu, żeby `!default` jej nie nadpisał.
        expect(scss.indexOf("$cfg-flagi-url")).toBeLessThan(scss.indexOf('@import "app-konfig"'));
    });
});

describe("kompilacja SCSS: przełącznik języka", () => {
    test("domyślnie flaga nad kodem i flaga brytyjska", () => {
        const css = kompiluj({});
        expect(css).toContain(".bpp-jezyk__flaga--en{background-image:url(\"../bpp/images/flagi/gb.svg\")}");
        expect(css).toContain(".bpp-jezyk__flaga--pl{background-image:url(\"../bpp/images/flagi/pl.svg\")}");
        expect(css).toMatch(/\.bpp-jezyk \.bpp-jezyk__wnetrze\{flex-direction:column/);
        expect(css).toContain(".bpp-jezyk .bpp-jezyk__kod{display:block}");
        expect(css).toContain(".bpp-jezyk .bpp-jezyk__flaga{display:block}");
        expect(css).not.toContain(".bpp-jezyk .bpp-jezyk__glob{display:block}");
    }, 30000);

    test.each([
        ["us", "flagi/us.svg"],
        ["gb-us", "flagi/gb-us.svg"],
    ])("flaga angielska %s", (flaga, plik) => {
        const css = kompiluj({ flaga_angielska: flaga });
        expect(css).toContain(plik);
        expect(css).not.toContain("flagi/gb.svg");
    }, 30000);

    test.each([
        ["kod_w_ramce", /\.bpp-jezyk \.bpp-jezyk__wnetrze\{padding:4px 6px;border:1\.5px solid currentColor/],
        ["glob_kod", /\.bpp-jezyk \.bpp-jezyk__glob\{display:block\}/],
        ["segment", /\.bpp-jezyk\[data-jezyk=en\]>li>a\.bpp-jezyk__przycisk\{order:-1/],
        ["nazwa", /\.bpp-jezyk \.bpp-jezyk__nazwa\{text-decoration:underline/],
        ["dymki", /\.bpp-jezyk \.bpp-jezyk__dymki\{display:block\}/],
        ["plakietka", /\.bpp-jezyk \.bpp-jezyk__wnetrze\{padding:5px 8px;border-radius:0;background:#284fab;color:#fefefe\}/],
        ["lista", /li\.bpp-jezyk__pozycja:focus-within>a\.bpp-jezyk__przycisk[^{]*\{opacity:1/],
        ["flaga_kod_kreska", /a\.bpp-jezyk__przycisk::after\{content:"";position:absolute/],
    ])("wariant %s ma swoje reguły", (wariant, wzor) => {
        const css = kompiluj({ ...PEŁNY, przelacznik_jezyka: wariant });
        expect(css).toMatch(wzor);
        // Domyślny układ w kolumnie tylko w wariancie domyślnym.
        expect(css).not.toMatch(/\.bpp-jezyk \.bpp-jezyk__wnetrze\{flex-direction:column/);
    }, 30000);
});

describe("kompilacja SCSS: bieżący język w wariantach segment i lista", () => {
    test.each(["segment", "lista"])("%s: bieżący język widoczny mimo reguły bazowej", (wariant) => {
        const css = kompiluj({ przelacznik_jezyka: wariant });
        // Ta sama specyficzność co bazowe `display:none` (i później w arkuszu).
        expect(css).toMatch(
            /\.top-bar \.dropdown\.menu\.bpp-jezyk>li>a\.bpp-jezyk__biezacy,\.title-bar \.dropdown\.menu\.bpp-jezyk>li>a\.bpp-jezyk__biezacy\{display:flex/,
        );
    }, 30000);

    test("lista: globus tylko przy bieżącym języku", () => {
        const css = kompiluj({ przelacznik_jezyka: "lista" });
        expect(css).toContain("a.bpp-jezyk__biezacy .bpp-jezyk__glob");
        expect(css).not.toContain(".bpp-jezyk .bpp-jezyk__glob{display:block}");
    }, 30000);
});
