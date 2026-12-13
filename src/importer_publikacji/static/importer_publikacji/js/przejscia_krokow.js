// Poziome przejście między krokami importera, zależne od kierunku:
// krok o wyższym numerze (zakładka dalej, „Dalej”) wjeżdża z prawej,
// o niższym (zakładka wcześniej, „Wstecz”) — z lewej. Zakładki stoją,
// animuje się tylko treść pod nimi. Kierunek to porównanie indeksów
// bieżącej zakładki (`data-indeks`) przed i po zmianie kroku:
//  * podmiana HTMX #importer-wizard — indeks sprzed `htmx:beforeSwap`,
//  * pełne przeładowanie — indeks zapisany w sessionStorage przy `pagehide`.
(function () {
    "use strict";

    var KLUCZ = "importer-publikacji-przejscie";
    var WAZNOSC_MS = 15000;
    var KLASA = {
        prawo: "importer-wjazd--z-prawej",
        lewo: "importer-wjazd--z-lewej",
    };

    function bezRuchu() {
        return (
            window.matchMedia &&
            window.matchMedia("(prefers-reduced-motion: reduce)").matches
        );
    }

    function biezacy(korzen) {
        var nav = (korzen || document).querySelector(".importer-kroki");
        if (!nav) return null;
        var li = nav.querySelector(".importer-kroki__krok--biezacy");
        if (!li) return null;
        return {
            nav: nav,
            sesja: nav.getAttribute("data-sesja") || "",
            indeks: parseInt(li.getAttribute("data-indeks"), 10),
        };
    }

    // Element z zakładkami i jego rodzic — animujemy rodzeństwo zakładek.
    function trescPodZakladkami(nav) {
        var blok = nav;
        var rodzic = nav.parentElement;
        if (
            rodzic &&
            (rodzic.classList.contains("importer-kroki-ramka") ||
                rodzic.id === "importer-zakladki-statusu")
        ) {
            blok = rodzic;
            rodzic = rodzic.parentElement;
        }
        if (!rodzic) return null;
        var elementy = Array.prototype.filter.call(
            rodzic.children,
            function (el) {
                return (
                    el !== blok &&
                    !el.classList.contains("importer-podglad") &&
                    el.tagName !== "STYLE" &&
                    el.tagName !== "SCRIPT"
                );
            }
        );
        return { rodzic: rodzic, elementy: elementy };
    }

    function animuj(poprzedni, obecny) {
        if (!poprzedni || !obecny || bezRuchu()) return;
        if (poprzedni.sesja && poprzedni.sesja !== obecny.sesja) return;
        if (isNaN(poprzedni.indeks) || isNaN(obecny.indeks)) return;
        if (poprzedni.indeks === obecny.indeks) return;
        var klasa = obecny.indeks > poprzedni.indeks ? KLASA.prawo : KLASA.lewo;
        var tresc = trescPodZakladkami(obecny.nav);
        if (!tresc || !tresc.elementy.length) return;
        // Bez poziomego paska przewijania na czas wjazdu.
        tresc.rodzic.classList.add("importer-przejscie-trwa");
        tresc.rodzic.setAttribute("data-przejscie", klasa);
        tresc.elementy.forEach(function (el) {
            el.classList.add(klasa);
        });
        var koniec = function () {
            tresc.rodzic.classList.remove("importer-przejscie-trwa");
            tresc.rodzic.removeAttribute("data-przejscie");
            tresc.elementy.forEach(function (el) {
                el.classList.remove(klasa);
            });
        };
        // animationend nie przychodzi, gdy animacja jest wyłączona w CSS.
        setTimeout(koniec, 400);
    }

    var przedPodmiana = null;
    document.addEventListener("htmx:beforeSwap", function (e) {
        if (e.detail.target.id !== "importer-wizard") return;
        przedPodmiana = biezacy(e.detail.target);
    });
    document.addEventListener("htmx:afterSwap", function (e) {
        if (e.detail.target.id !== "importer-wizard") return;
        var poprzedni = przedPodmiana;
        przedPodmiana = null;
        animuj(poprzedni, biezacy(e.detail.target));
    });

    window.addEventListener("pagehide", function () {
        var stan = biezacy();
        if (!stan) return;
        try {
            sessionStorage.setItem(
                KLUCZ,
                JSON.stringify({
                    sesja: stan.sesja,
                    indeks: stan.indeks,
                    czas: Date.now(),
                })
            );
        } catch (blad) {
            // Brak sessionStorage (tryb prywatny, limit) — po prostu bez animacji.
            console.warn("importer: nie zapisano kierunku przejścia", blad);
        }
    });

    function poZaladowaniu() {
        var zapis;
        try {
            zapis = JSON.parse(sessionStorage.getItem(KLUCZ) || "null");
            sessionStorage.removeItem(KLUCZ);
        } catch (blad) {
            console.warn("importer: nie odczytano kierunku przejścia", blad);
            return;
        }
        if (!zapis || Date.now() - zapis.czas > WAZNOSC_MS) return;
        animuj(zapis, biezacy());
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", poZaladowaniu);
    } else {
        poZaladowaniu();
    }
})();
