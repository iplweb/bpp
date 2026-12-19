/*
 * Pigułka trybu kolorów ☀ | ☾ na pasku menu (tryb_kolorow_pigulka.html).
 *
 * Każdy motyw ma tryb domyślny — <html data-tryb-domyslny="jasny|ciemny|auto">
 * (zwykłe motywy: jasny, `*-ciemny`: ciemny, `*-auto` i konfigurator
 * w trybie automatycznym: wg ustawień systemu) — i drugą wersję, którą
 * odwiedzający włącza pigułką. Cała pigułka to JEDEN przycisk: każdy klik
 * (w słońce, w księżyc — bez różnicy) przełącza widoczny tryb na drugi.
 * Przełączenie na tryb domyślny kasuje wybór ręczny, na drugi — zapisuje go.
 *
 * Wybór trzymamy w localStorage („bpp-tryb-kolorow”), bez serwera — działa
 * dla niezalogowanych, a strona główna jest dla nich w cache. Atrybut
 * <html data-tryb-kolorow="jasny|ciemny"> ustawia przy wczytaniu krótki
 * skrypt w <head> (tryb-kolorow-start.js, przed CSS). Wygląd pigułki (położenie suwaka,
 * znacznik wyboru ręcznego) liczy CSS z tych atrybutów i media query systemu
 * — od pierwszej klatki, bez czekania na ten skrypt. Tu tylko kliknięcia,
 * klawiatura (Spacja/Enter) oraz aria-checked i title.
 *
 * Semantyka: role="switch" „Tryb ciemny”, aria-checked = widać tryb ciemny.
 */
(function () {

    "use strict";

    // FD 669: teksty po polsku jako msgid; po angielsku z katalogu
    // jsi18n-en.js (window.gettext).
    function _(tekst) {
        return window.gettext ? window.gettext(tekst) : tekst;
    }

    var KLUCZ = "bpp-tryb-kolorow";
    var DRUGI = { jasny: "ciemny", ciemny: "jasny" };
    // Tytuł przełącznika: tryb, NA KTÓRY się przełącza (FD 669: całe zdania
    // do tłumaczenia, bez sklejania „tryb ” + nazwa).
    var TYTUL_PRZELACZNIKA = {
        ciemny: _("Przełącz na tryb ciemny"),
        jasny: _("Przełącz na tryb jasny")
    };
    var systemCiemny = window.matchMedia
        ? window.matchMedia("(prefers-color-scheme: dark)")
        : null;

    // Wybór ręczny: "jasny" | "ciemny" albo "auto" (brak atrybutu).
    function biezacy() {
        var t = document.documentElement.getAttribute("data-tryb-kolorow");
        return t === "jasny" || t === "ciemny" ? t : "auto";
    }

    // Tryb motywu bez wyboru odwiedzającego: "jasny" | "ciemny" | "auto".
    function domyslny() {
        var t = document.documentElement.getAttribute("data-tryb-domyslny");
        return t === "ciemny" || t === "auto" ? t : "jasny";
    }

    // Co widać bez wyboru odwiedzającego.
    function domyslnyWidoczny() {
        var t = domyslny();
        if (t !== "auto") return t;
        return systemCiemny && systemCiemny.matches ? "ciemny" : "jasny";
    }

    // Tryb, który faktycznie widać.
    function widoczny() {
        var t = biezacy();
        return t !== "auto" ? t : domyslnyWidoczny();
    }

    function zapamietaj(tryb) {
        try {
            if (tryb === "auto") window.localStorage.removeItem(KLUCZ);
            else window.localStorage.setItem(KLUCZ, tryb);
        } catch (e) {
            // localStorage zablokowany — wybór działa tylko do przeładowania.
            if (e.name !== "SecurityError") throw e;
        }
    }

    function odswiezPigulki() {
        var tryb = widoczny();
        document.querySelectorAll(".bpp-pigulka__przelacznik").forEach(function (el) {
            el.setAttribute("aria-checked", tryb === "ciemny" ? "true" : "false");
            el.setAttribute("title", TYTUL_PRZELACZNIKA[DRUGI[tryb]]);
        });
    }

    function ustaw(tryb) {
        if (tryb !== "auto" && !DRUGI[tryb]) return;
        if (tryb === "auto") document.documentElement.removeAttribute("data-tryb-kolorow");
        else document.documentElement.setAttribute("data-tryb-kolorow", tryb);
        zapamietaj(tryb);
        odswiezPigulki();
    }

    // Widoczny tryb → drugi. Gdy ten drugi jest domyślny — bez wyboru ręcznego
    // (bez wpisu w localStorage), inaczej wymuś go.
    function przelacz() {
        var tryb = DRUGI[widoczny()];
        ustaw(tryb === domyslnyWidoczny() ? "auto" : tryb);
    }

    function naPrzelaczniku(zdarzenie) {
        var cel = zdarzenie.target;
        return !!(cel && cel.closest && cel.closest(".bpp-pigulka__przelacznik"));
    }

    document.addEventListener("click", function (e) {
        if (!naPrzelaczniku(e)) return;
        e.preventDefault();
        przelacz();
    });

    document.addEventListener("keydown", function (e) {
        if ((e.key !== " " && e.key !== "Enter") || !naPrzelaczniku(e)) return;
        e.preventDefault();
        if (!e.repeat) przelacz(); // przytrzymany klawisz nie miga trybami
    });

    // Zmiana trybu w systemie (tryb automatyczny) — inny widoczny tryb.
    if (systemCiemny && systemCiemny.addEventListener) {
        systemCiemny.addEventListener("change", odswiezPigulki);
    }

    // Wybór w innej karcie tej samej witryny.
    window.addEventListener("storage", function (e) {
        if (e.key !== KLUCZ) return;
        var t = e.newValue;
        if (t === "jasny" || t === "ciemny") {
            document.documentElement.setAttribute("data-tryb-kolorow", t);
        } else {
            document.documentElement.removeAttribute("data-tryb-kolorow");
        }
        odswiezPigulki();
    });

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", odswiezPigulki);
    } else {
        odswiezPigulki();
    }

    window.bppTrybKolorow = {
        ustaw: ustaw,
        przelacz: przelacz,
        biezacy: biezacy,
        domyslny: domyslny,
        widoczny: widoczny,
    };
})();
