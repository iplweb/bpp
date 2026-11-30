/*
 * Moduł redagowania: blokada drugiego wysłania formularza (podwójne kliknięcie
 * „Zapisz”). Obejmuje przyciski z admin/submit_line.html (stopka z atrybutem
 * data-blokada-zapisu) oraz „Zapisz” na listach z edycją w wierszach.
 * Akcje na listach, eksporty, podglądy w nowej karcie i GET-y są poza blokadą.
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
    var zablokowane = new Map(); // formularz → funkcja cofająca blokadę

    function chroniony(form, przycisk) {
        // getAttribute, bo pole o nazwie np. „target” przesłania form.target.
        if ((form.getAttribute("method") || "").toLowerCase() !== "post") {
            return false;
        }
        var cel = (przycisk && przycisk.getAttribute("formtarget")) ||
            form.getAttribute("target");
        if (cel && cel !== "_self") {
            return false;
        }
        if (form.getAttribute("id") === "grp-changelist-form") {
            return !!przycisk && przycisk.name === "_save";
        }
        return form.querySelector("[data-blokada-zapisu]") !== null;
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

    function zablokuj(form, przycisk) {
        var cofnij = [];
        zablokowane.set(form, function () {
            cofnij.forEach(function (f) { f(); });
        });
        // Wygląd dopiero po zebraniu danych formularza przez przeglądarkę —
        // spinner zmienia napis (value) przycisku.
        var opoznienie = window.setTimeout(function () {
            form.querySelectorAll(
                ".grp-submit-row input[type=submit]"
            ).forEach(function (b) {
                b.classList.add("submit-button-animating");
                b.style.opacity = "0.6";
                b.setAttribute("aria-disabled", "true");
                cofnij.push(function () {
                    b.classList.remove("submit-button-animating");
                    b.style.opacity = "";
                    b.removeAttribute("aria-disabled");
                });
            });
            if (przycisk && przycisk.tagName === "INPUT") {
                var safari = /^((?!chrome|android).)*safari/i.test(navigator.userAgent);
                cofnij.push((safari ? spinnerSafari : spinnerTekstowy)(przycisk));
            }
        }, 10);
        var limit = window.setTimeout(function () {
            odblokuj(form);
        }, ODBLOKUJ_PO_MS);
        cofnij.push(function () {
            window.clearTimeout(opoznienie);
            window.clearTimeout(limit);
        });
    }

    function odblokuj(form) {
        var cofnij = zablokowane.get(form);
        if (cofnij) {
            zablokowane.delete(form);
            cofnij();
        }
    }

    // Faza przechwytywania: drugie wysłanie nie dociera już do innych skryptów.
    window.addEventListener("submit", function (e) {
        if (zablokowane.has(e.target)) {
            e.preventDefault();
            e.stopImmediatePropagation();
        }
    }, true);

    // Koniec bąbelkowania: wszystkie inne skrypty zdążyły zatrzymać wysłanie.
    window.addEventListener("submit", function (e) {
        if (!e.defaultPrevented && chroniony(e.target, e.submitter)) {
            zablokuj(e.target, e.submitter);
        }
    });

    // Powrót przyciskiem „wstecz” przywraca stronę z pamięci (bfcache)
    // razem z blokadą.
    window.addEventListener("pageshow", function (e) {
        if (e.persisted) {
            Array.from(zablokowane.keys()).forEach(odblokuj);
        }
    });
})();
