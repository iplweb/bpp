/*
 * Blokada drugiego wysłania formularza (podwójne kliknięcie) — cały serwis:
 * strony publiczne (bare.html) i moduł redagowania (admin/base_site.html).
 *
 * Domyślnie objęty jest KAŻDY formularz POST, także wysyłany ze skryptu przez
 * form.submit() i formularz budowany w locie („Toż”). Poza blokadą:
 * - GET oraz wysyłka do innego okna/ramki (target/formtarget, Ctrl+klik),
 * - formularz albo przycisk z atrybutem data-bez-blokady — odpowiedź-plik
 *   (strona się nie przeładowuje), wyszukiwarki,
 * - formularze obsługiwane przez htmx/AJAX (preventDefault): htmx niżej,
 *   pozostałe pilnują się same.
 * Akcje na listach redagowania mogą zwrócić plik, więc blokada jest tam krótka.
 *
 * Link zmieniający dane (GET): atrybut data-jedno-klikniecie.
 *
 * Przyciski NIE dostają „disabled” — nazwa klikniętego (_save, _continue…)
 * musi dojść do serwera, a Firefox pamięta „disabled” po odświeżeniu strony.
 * Blokowane jest samo zdarzenie submit, które powstaje dopiero po przejściu
 * walidacji HTML5; formularz zatrzymany przez inny skrypt (preventDefault)
 * nie zostaje zablokowany.
 */
(function () {
    "use strict";

    // Gdyby strona jednak nie odeszła (np. zerwane połączenie, przerwane
    // ładowanie), formularz sam wraca do użytku.
    var ODBLOKUJ_PO_MS = 60000;
    // Akcja na liście może zwrócić plik — wtedy strona zostaje.
    var ODBLOKUJ_AKCJE_PO_MS = 3000;
    // formularz → {odcisk, cofnij}; odcisk tylko dla wysłanych ze skryptu.
    var zablokowane = new Map();
    var zablokowaneLinki = new Map(); // link → timer
    var klikZModyfikatorem = null;

    function bezBlokady(element) {
        return !!element && element.hasAttribute("data-bez-blokady");
    }

    function chroniony(form, przycisk) {
        // getAttribute, bo pole o nazwie np. „target” przesłania form.target.
        var metoda = (przycisk && przycisk.getAttribute("formmethod")) ||
            form.getAttribute("method") || "";
        if (metoda.toLowerCase() !== "post") {
            return false;
        }
        var cel = (przycisk && przycisk.getAttribute("formtarget")) ||
            form.getAttribute("target");
        if (cel && cel !== "_self") {
            return false;
        }
        // Ctrl/Shift/⌘ + klik otwiera wynik w nowej karcie — ta zostaje.
        if (przycisk && przycisk === klikZModyfikatorem) {
            return false;
        }
        return !bezBlokady(form) && !bezBlokady(przycisk);
    }

    function czasBlokady(form, przycisk) {
        var akcjaNaLiscie = form.getAttribute("id") === "grp-changelist-form" &&
            !(przycisk && przycisk.name === "_save");
        return akcjaNaLiscie ? ODBLOKUJ_AKCJE_PO_MS : ODBLOKUJ_PO_MS;
    }

    function daneFormularza(form) {
        return Array.from(new FormData(form).entries()).map(function (para) {
            var w = para[1];
            return [para[0], typeof w === "string" ? w : [w.name, w.size]];
        });
    }

    function odciskFormularza(form) {
        return JSON.stringify([
            new URL(form.getAttribute("action") || "", document.baseURI).href,
            daneFormularza(form)
        ]);
    }

    function przyciskiWysylajace(form) {
        return Array.from(form.querySelectorAll("button, input")).filter(
            function (b) {
                return b.type === "submit" || b.type === "image";
            }
        );
    }

    // Safari wstrzymuje skrypty przy opuszczaniu strony — tam kręci się
    // element z animacją CSS (style w admin/submit_line.html).
    function spinnerSafari(przycisk) {
        var oslona = document.createElement("span");
        oslona.style.position = "relative";
        oslona.style.display = "inline-block";
        var spinner = document.createElement("span");
        spinner.className = "safari-spinner";
        przycisk.parentNode.insertBefore(oslona, przycisk);
        oslona.appendChild(przycisk);
        oslona.appendChild(spinner);
        przycisk.classList.add("submit-button-safari-active");
        return function () {
            oslona.parentNode.insertBefore(przycisk, oslona);
            oslona.remove();
            przycisk.classList.remove("submit-button-safari-active");
        };
    }

    function spinnerTekstowy(przycisk) {
        var znaki = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"];
        var napis = przycisk.value;
        var styl = {
            width: przycisk.style.width,
            textAlign: przycisk.style.textAlign
        };
        var i = 0;
        przycisk.style.width = przycisk.offsetWidth + "px";
        przycisk.value = znaki[0] + " " + napis;
        var szerokosc = przycisk.scrollWidth + 13;
        przycisk.value = napis;
        przycisk.style.textAlign = "right";
        przycisk.offsetHeight; // reflow, żeby zadziałało przejście szerokości
        przycisk.style.width = szerokosc + "px";
        var interwal = window.setInterval(function () {
            przycisk.value = znaki[i] + " " + napis;
            i = (i + 1) % znaki.length;
        }, 75);
        return function () {
            window.clearInterval(interwal);
            przycisk.value = napis;
            Object.assign(przycisk.style, styl);
        };
    }

    function zablokuj(form, przycisk, odcisk) {
        var cofnij = [];
        odblokuj(form);
        zablokowane.set(form, {
            odcisk: odcisk,
            cofnij: function () {
                cofnij.forEach(function (f) { f(); });
            }
        });
        // Wygląd dopiero po zebraniu danych formularza przez przeglądarkę —
        // spinner zmienia napis (value) przycisku.
        var opoznienie = window.setTimeout(function () {
            var przyciski = przyciskiWysylajace(form);
            if (przycisk && przyciski.indexOf(przycisk) === -1) {
                przyciski.push(przycisk); // przycisk spoza formularza (form="…")
            }
            przyciski.forEach(function (b) {
                var styl = { opacity: b.style.opacity, cursor: b.style.cursor };
                b.classList.add("submit-button-animating");
                b.style.opacity = "0.6";
                b.style.cursor = "progress";
                b.setAttribute("aria-disabled", "true");
                cofnij.push(function () {
                    b.classList.remove("submit-button-animating");
                    Object.assign(b.style, styl);
                    b.removeAttribute("aria-disabled");
                });
            });
            // Kręciołek ma style w admin/submit_line.html — tylko tam.
            if (przycisk && przycisk.tagName === "INPUT" &&
                przycisk.closest("[data-blokada-zapisu]")) {
                var safari = /^((?!chrome|android).)*safari/i.test(navigator.userAgent);
                cofnij.push((safari ? spinnerSafari : spinnerTekstowy)(przycisk));
            }
        }, 10);
        var limit = window.setTimeout(function () {
            odblokuj(form);
        }, czasBlokady(form, przycisk));
        cofnij.push(function () {
            window.clearTimeout(opoznienie);
            window.clearTimeout(limit);
        });
    }

    function odblokuj(form) {
        var stan = zablokowane.get(form);
        if (stan) {
            zablokowane.delete(form);
            stan.cofnij();
        }
    }

    window.addEventListener("click", function (e) {
        klikZModyfikatorem = e.target instanceof Element &&
            (e.ctrlKey || e.metaKey || e.shiftKey)
            ? e.target.closest("button, input")
            : null;
    }, true);

    // Faza przechwytywania: drugie wysłanie nie dociera już do innych skryptów
    // (w tym do „confirm”).
    window.addEventListener("submit", function (e) {
        if (zablokowane.has(e.target) && !bezBlokady(e.submitter)) {
            e.preventDefault();
            e.stopImmediatePropagation();
        }
    }, true);

    // Koniec bąbelkowania: wszystkie inne skrypty zdążyły zatrzymać wysłanie.
    window.addEventListener("submit", function (e) {
        if (!e.defaultPrevented && chroniony(e.target, e.submitter)) {
            zablokuj(e.target, e.submitter, null);
        }
    });

    // form.submit() ze skryptu nie wywołuje zdarzenia submit. Skrypty budujące
    // formularz w locie tworzą przy każdym kliknięciu nowy element, dlatego
    // drugie wysłanie poznajemy też po adresie i danych.
    var wyslijNatywnie = HTMLFormElement.prototype.submit;
    HTMLFormElement.prototype.submit = function () {
        if (zablokowane.has(this)) {
            return;
        }
        if (chroniony(this, null)) {
            var odcisk = odciskFormularza(this);
            var powtorka = Array.from(zablokowane.values()).some(function (stan) {
                return stan.odcisk === odcisk;
            });
            if (powtorka) {
                return;
            }
            zablokuj(this, null, odcisk);
        }
        wyslijNatywnie.call(this);
    };

    // Linki wykonujące operację (GET). Przechwytywanie zatrzymuje drugie
    // kliknięcie przed „confirm”, bąbelkowanie włącza blokadę po nim.
    window.addEventListener("click", function (e) {
        if (e.target instanceof Element &&
            zablokowaneLinki.has(e.target.closest("a"))) {
            e.preventDefault();
            e.stopImmediatePropagation();
        }
    }, true);

    window.addEventListener("click", function (e) {
        var link = e.target instanceof Element &&
            e.target.closest("a[data-jedno-klikniecie]");
        if (!link || e.defaultPrevented || e.button !== 0 ||
            e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) {
            return;
        }
        link.setAttribute("aria-disabled", "true");
        link.style.opacity = "0.6";
        zablokowaneLinki.set(link, window.setTimeout(function () {
            odblokujLink(link);
        }, ODBLOKUJ_PO_MS));
    });

    function odblokujLink(link) {
        window.clearTimeout(zablokowaneLinki.get(link));
        zablokowaneLinki.delete(link);
        link.removeAttribute("aria-disabled");
        link.style.opacity = "";
    }

    /*
     * htmx: drugie kliknięcie w trakcie żądania htmx domyślnie kolejkuje
     * i wysyła po pierwszym. Powtórka tego samego (ten sam element, przycisk
     * i dane) jest odrzucana do końca żądania; zmiana pola i żądania
     * automatyczne działają jak dotąd.
     */
    var htmxWToku = new Map(); // element → {klucz, xhr}

    function kluczHtmx(element, zdarzenie) {
        if (!zdarzenie || (zdarzenie.type !== "click" && zdarzenie.type !== "submit")) {
            return null;
        }
        var form = element.closest("form");
        var przycisk = zdarzenie.submitter;
        return JSON.stringify([
            przycisk ? [przycisk.name, przycisk.value] : null,
            form ? daneFormularza(form) : null
        ]);
    }

    document.addEventListener("htmx:confirm", function (e) {
        var wToku = htmxWToku.get(e.detail.elt);
        if (wToku && e.detail.verb !== "get" &&
            wToku.klucz === kluczHtmx(e.detail.elt, e.detail.triggeringEvent)) {
            e.preventDefault();
        }
    });

    document.addEventListener("htmx:beforeSend", function (e) {
        var zadanie = e.detail.requestConfig;
        var xhr = e.detail.xhr;
        var klucz = zadanie.verb === "get"
            ? null
            : kluczHtmx(zadanie.elt, zadanie.triggeringEvent);
        if (klucz === null) {
            return;
        }
        htmxWToku.set(zadanie.elt, { klucz: klucz, xhr: xhr });
        xhr.addEventListener("loadend", function () {
            // Przekierowanie/odświeżenie: strona zaraz odejdzie, blokada zostaje.
            var strona = xhr.getResponseHeader("HX-Redirect") ||
                xhr.getResponseHeader("HX-Refresh");
            window.setTimeout(function () {
                var wToku = htmxWToku.get(zadanie.elt);
                if (wToku && wToku.xhr === xhr) {
                    htmxWToku.delete(zadanie.elt);
                }
            }, strona ? ODBLOKUJ_PO_MS : 0);
        });
    });

    // Powrót przyciskiem „wstecz” przywraca stronę z pamięci (bfcache)
    // razem z blokadą.
    window.addEventListener("pageshow", function (e) {
        if (e.persisted) {
            Array.from(zablokowane.keys()).forEach(odblokuj);
            Array.from(zablokowaneLinki.keys()).forEach(odblokujLink);
            htmxWToku.clear();
        }
    });
})();
