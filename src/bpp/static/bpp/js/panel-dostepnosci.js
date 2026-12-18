/*
 * Panel ułatwień dostępu (panel_dostepnosci.html, scss/panel-dostepnosci.scss).
 *
 * Ustawienia to atrybuty <html> zapisane w localStorage („bpp-dostepnosc”,
 * opis wpisu: panel-dostepnosci-start.js — ten ustawia je przed pierwszym
 * rysowaniem). Tu: pokazanie przycisku, otwieranie i zamykanie panelu,
 * zapis zmian, dołączenie arkusza wysokiego kontrastu po jego włączeniu.
 * Jasne / ciemne zmienia pigułka trybu kolorów (window.bppTrybKolorow,
 * tryb-kolorow.js) — panel tylko woła jej funkcje.
 *
 * Panel to „disclosure”: przycisk z aria-expanded, panel to opisana grupa
 * (role="group", bez elementu form — testy i skrypty biorą pierwszy formularz
 * strony) ze zwykłymi polami w <fieldset>; pole rozpoznajemy po data-pole. Escape zamyka panel i wraca fokusem na
 * przycisk; kliknięcie obok albo wyjście z panelu Tabem też go zamyka.
 */
(function () {
    "use strict";

    var KLUCZ = "bpp-dostepnosc";
    var FLAGI = ["odstepy", "czcionka", "do-lewej", "linki", "fokus"];
    var SYSTEM = {
        kontrast: "(prefers-contrast: more)",
        ruch: "(prefers-reduced-motion: reduce)",
    };
    var WLACZONY = { kontrast: "wysoki", ruch: "mniej" };
    var html = document.documentElement;

    function system(zapytanie) {
        return !!(window.matchMedia && window.matchMedia(zapytanie).matches);
    }

    // localStorage bywa zablokowany (ustawienia prywatności) — wtedy
    // ustawienia działają tylko na tej stronie.
    function wczytaj() {
        try {
            var u = JSON.parse(window.localStorage.getItem(KLUCZ) || "{}");
            return u && typeof u === "object" ? u : {};
        } catch (e) {
            if (e.name === "SecurityError" || e instanceof SyntaxError) return {};
            throw e;
        }
    }

    function zapisz(u) {
        try {
            if (Object.keys(u).length) {
                window.localStorage.setItem(KLUCZ, JSON.stringify(u));
            } else {
                window.localStorage.removeItem(KLUCZ);
            }
        } catch (e) {
            if (e.name !== "SecurityError" && e.name !== "QuotaExceededError") throw e;
        }
    }

    function atrybut(nazwa, wlaczony, wartosc) {
        if (wlaczony) html.setAttribute(nazwa, wartosc || "");
        else html.removeAttribute(nazwa);
    }

    function arkuszKontrastu() {
        if (document.getElementById("bpp-wysoki-kontrast")) return;
        var skrypt = document.querySelector("script[data-wysoki-kontrast]");
        if (!skrypt) return;
        var link = document.createElement("link");
        link.rel = "stylesheet";
        link.href = skrypt.getAttribute("data-wysoki-kontrast");
        link.id = "bpp-wysoki-kontrast";
        document.head.appendChild(link);
    }

    function zastosuj(u) {
        var kontrast = u.kontrast ? u.kontrast === "wysoki" : system(SYSTEM.kontrast);
        if (kontrast) arkuszKontrastu();
        atrybut("data-kontrast", kontrast, "wysoki");
        atrybut(
            "data-dostepnosc-ruch",
            u.ruch ? u.ruch === "mniej" : system(SYSTEM.ruch),
        );
        var tekst = u.tekst === "1" || u.tekst === "2" || u.tekst === "3";
        atrybut("data-tekst", tekst, u.tekst);
        FLAGI.forEach(function (f) {
            atrybut("data-dostepnosc-" + f, u[f] === true);
        });
    }

    // Kontrast i ruch: „włączone” jak w systemie, dopóki odwiedzający nie
    // zdecyduje — wybór zgodny z systemem kasuje wpis.
    function ustawZSystemem(u, nazwa, wlaczony) {
        if (wlaczony === system(SYSTEM[nazwa])) delete u[nazwa];
        else u[nazwa] = wlaczony ? WLACZONY[nazwa] : "normalny";
    }

    function tryby() {
        return window.bppTrybKolorow || null;
    }

    // Pola wszystkich kopii panelu pokazują to, co widać na stronie.
    function odswiez() {
        var u = wczytaj();
        // Kropka na przycisku: zapisane ustawienie (tryb kolorów ma pigułkę).
        var zmienione = Object.keys(u).length > 0;
        var t = tryby();
        document.querySelectorAll("[data-bpp-dostepnosc]").forEach(function (box) {
            box.toggleAttribute("data-zmienione", zmienione);
            var pola = function (nazwa) {
                return box.querySelectorAll('[data-pole="' + nazwa + '"]');
            };
            var zaznacz = function (nazwa, wlaczony) {
                pola(nazwa).forEach(function (p) {
                    p.checked = wlaczony;
                });
            };
            box.querySelector("[data-bpp-dostepnosc-tryby]").hidden = !t;
            if (t) {
                var widac = t.widoczny();
                pola("tryb").forEach(function (p) {
                    p.checked = p.value === widac;
                });
            }
            var tekst = html.getAttribute("data-tekst") || "";
            pola("tekst").forEach(function (p) {
                p.checked = p.value === tekst;
            });
            zaznacz("kontrast", html.getAttribute("data-kontrast") === "wysoki");
            zaznacz("ruch", html.hasAttribute("data-dostepnosc-ruch"));
            FLAGI.forEach(function (fl) {
                zaznacz(fl, html.hasAttribute("data-dostepnosc-" + fl));
            });
        });
    }

    function otworz(box, pokaz) {
        var przycisk = box.querySelector(".bpp-dostepnosc__przycisk");
        if (!przycisk) return; // strona „Ułatwienia dostępu”: zawsze otwarty
        var panel = box.querySelector(".bpp-dostepnosc__panel");
        if (pokaz) {
            document
                .querySelectorAll('.bpp-dostepnosc__przycisk[aria-expanded="true"]')
                .forEach(function (inny) {
                    otworz(inny.closest("[data-bpp-dostepnosc]"), false);
                });
            odswiez();
            // W stronę szerszej części okna (na telefonie przycisk jest po lewej).
            var r = przycisk.getBoundingClientRect();
            panel.classList.toggle(
                "bpp-dostepnosc__panel--od-lewej",
                r.left + r.width / 2 < html.clientWidth / 2,
            );
        }
        panel.hidden = !pokaz;
        przycisk.setAttribute("aria-expanded", pokaz ? "true" : "false");
    }

    function otwartyPanel(cel) {
        var box = cel && cel.closest ? cel.closest("[data-bpp-dostepnosc]") : null;
        if (!box) return null;
        var p = box.querySelector('.bpp-dostepnosc__przycisk[aria-expanded="true"]');
        return p ? box : null;
    }

    function przelaczPrzyciskiem(przycisk) {
        otworz(
            przycisk.closest("[data-bpp-dostepnosc]"),
            przycisk.getAttribute("aria-expanded") !== "true",
        );
    }

    document.addEventListener("click", function (e) {
        var przycisk = e.target.closest && e.target.closest(".bpp-dostepnosc__przycisk");
        if (przycisk) {
            e.preventDefault(); // href prowadzi na stronę z ustawieniami
            przelaczPrzyciskiem(przycisk);
            return;
        }
        if (e.target.closest && e.target.closest("[data-bpp-dostepnosc-reset]")) {
            zapisz({});
            var t = tryby();
            if (t) t.ustaw("auto");
            zastosuj({});
            odswiez();
            window.dispatchEvent(new Event("resize"));
            return;
        }
        document.querySelectorAll("[data-bpp-dostepnosc]").forEach(function (box) {
            if (!box.contains(e.target)) otworz(box, false);
        });
    });

    document.addEventListener("keydown", function (e) {
        var przycisk = e.target.closest && e.target.closest(".bpp-dostepnosc__przycisk");
        // Przycisk to link z role="button" — Spacja też go naciska.
        if (przycisk && e.key === " ") {
            e.preventDefault();
            if (!e.repeat) przelaczPrzyciskiem(przycisk);
            return;
        }
        if (e.key !== "Escape") return;
        var box = otwartyPanel(e.target);
        if (box) {
            otworz(box, false);
            box.querySelector(".bpp-dostepnosc__przycisk").focus();
        }
    });

    // Wyjście z panelu klawiaturą (Tab za ostatnim polem) zamyka go.
    document.addEventListener("focusout", function (e) {
        var box = otwartyPanel(e.target);
        if (box && e.relatedTarget && !box.contains(e.relatedTarget)) {
            otworz(box, false);
        }
    });

    document.addEventListener("change", function (e) {
        var pole = e.target;
        if (!pole.closest || !pole.closest(".bpp-dostepnosc__panel")) return;
        var nazwa = pole.getAttribute("data-pole");
        var u = wczytaj();
        if (nazwa === "tryb") {
            var t = tryby();
            if (t && t.widoczny() !== pole.value) t.przelacz();
        } else if (nazwa === "tekst") {
            if (pole.value) u.tekst = pole.value;
            else delete u.tekst;
        } else if (nazwa === "kontrast" || nazwa === "ruch") {
            ustawZSystemem(u, nazwa, pole.checked);
        } else if (FLAGI.indexOf(nazwa) !== -1) {
            if (pole.checked) u[nazwa] = true;
            else delete u[nazwa];
        }
        zapisz(u);
        zastosuj(u);
        odswiez();
        // Wielkość tekstu, odstępy, czcionka zmieniają wysokość paska menu —
        // pasek-gorny.js przelicza położenie pasków sticky przy „resize”.
        window.dispatchEvent(new Event("resize"));
    });

    // Zmiana w innej karcie tej samej witryny.
    window.addEventListener("storage", function (e) {
        if (e.key !== KLUCZ) return;
        zastosuj(wczytaj());
        odswiez();
    });

    function start() {
        document.querySelectorAll("[data-bpp-dostepnosc]").forEach(function (box) {
            box.hidden = false;
        });
        odswiez();
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", start);
    } else {
        start();
    }
})();
