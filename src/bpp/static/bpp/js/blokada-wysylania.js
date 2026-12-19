/*
 * Blokada drugiego wysłania formularza (podwójne kliknięcie) — cały serwis:
 * strony publiczne (bare.html) i moduł redagowania (admin/base_site.html).
 *
 * Domyślnie objęty jest KAŻDY formularz POST, także wysyłany ze skryptu przez
 * form.submit() i formularz budowany w locie („Toż”). Poza blokadą:
 * - GET oraz wysyłka do innego okna/ramki (target/formtarget, Ctrl+klik),
 * - formularz albo przycisk z atrybutem data-bez-blokady (wyszukiwarki),
 * - formularze obsługiwane przez htmx/AJAX (preventDefault): htmx niżej,
 *   pozostałe pilnują się same.
 *
 * Eksporty (data-pobieranie na formularzu, przycisku albo linku — także GET —
 * i akcje list z data-akcje-plik) skrypt wysyła sam
 * i sam zapisuje plik — strona zostaje także wtedy, gdy serwer zawiedzie
 * (django_bpp/pobieranie.py).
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

    // FD 669: teksty po polsku jako msgid; po angielsku z katalogu
    // jsi18n-en.js (window.gettext).
    function _(tekst) {
        return window.gettext ? window.gettext(tekst) : tekst;
    }

    // Gdyby strona jednak nie odeszła (np. zerwane połączenie, przerwane
    // ładowanie), formularz sam wraca do użytku.
    var ODBLOKUJ_PO_MS = 60000;
    var BLAD = _("Błąd, pliku nie pobrano. Spróbuj ponownie.");
    var BLAD_DOSTEPU = _(
        "Błąd, pliku nie pobrano. Brak dostępu — jeśli sesja " +
        "wygasła, zaloguj się ponownie (np. w nowej karcie) i spróbuj jeszcze raz."
    );
    var NAGLOWEK_POBIERANIA = "X-BPP-Pobieranie";
    // Firefox i Safari przerywają żądanie, zanim strona faktycznie odejdzie.
    var CZEKAJ_NA_ODEJSCIE_MS = 3000;
    // formularz lub link → {odcisk, cofnij}; odcisk tylko dla wysłanych ze skryptu.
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
        if (metoda.toLowerCase() !== "post" && !pobieranie(form, przycisk)) {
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

    // Czy odpowiedzią (o ile się uda) na pewno jest plik: przycisk lub formularz,
    // raport w formacie innym niż HTML (data-pobieranie="pole formatu") albo
    // akcja listy oznaczona na serwerze (zwraca_plik).
    function pobieranie(form, przycisk) {
        var dane = new FormData(form);
        if (przycisk && przycisk.hasAttribute("data-pobieranie")) {
            return true;
        }
        if (form.hasAttribute("data-pobieranie")) {
            var pole = form.getAttribute("data-pobieranie");
            return !pole || dane.get(pole) !== "html";
        }
        var akcje = (form.getAttribute("data-akcje-plik") || "").split(" ");
        return !!przycisk && przycisk.name !== "_save" &&
            akcje.indexOf(dane.get("action")) !== -1;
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

    function stanPrzygotowywania(przycisk) {
        var napis = _("Przygotowuję…");
        if (przycisk.tagName === "INPUT") {
            var wartosc = przycisk.value;
            przycisk.value = napis;
            return function () { przycisk.value = wartosc; };
        }
        var tresc = Array.from(przycisk.childNodes);
        przycisk.replaceChildren(napis);
        return function () {
            przycisk.replaceChildren.apply(przycisk, tresc);
        };
    }

    var komunikaty = new WeakMap(); // formularz/link → pokazany komunikat

    function usunKomunikat(form) {
        var ramka = komunikaty.get(form);
        if (ramka) {
            ramka.remove();
        }
    }

    function pokazKomunikat(form, przycisk, tekst) {
        var ramka = document.createElement("div");
        komunikaty.set(form, ramka);
        ramka.setAttribute("data-blokada-komunikat", "");
        ramka.setAttribute("role", "status");
        ramka.setAttribute("aria-live", "polite");
        ramka.style.cssText = "clear:both;margin:8px 0;padding:8px 12px;" +
            "border:1px solid #b7791f;background:#fffaeb;color:#4a3000;" +
            "line-height:1.4;max-width:40em;white-space:normal;text-align:left";
        var tresc = document.createElement("span");
        var zamknij = document.createElement("button");
        zamknij.type = "button";
        zamknij.setAttribute("aria-label", _("Zamknij komunikat"));
        zamknij.textContent = "×";
        zamknij.style.cssText = "all:unset;cursor:pointer;float:right;" +
            "margin-left:12px;font-size:1.3em;line-height:1;outline:revert";
        zamknij.addEventListener("click", function () { ramka.remove(); });
        ramka.append(zamknij, tresc);
        if (przycisk && form.contains(przycisk)) {
            przycisk.insertAdjacentElement("afterend", ramka);
        } else {
            form.append(ramka);
        }
        if (ramka.getClientRects().length === 0) {
            // Link w menu, które zdążyło się zwinąć.
            ramka.style.cssText += ";position:fixed;left:16px;bottom:16px;z-index:10000";
            document.body.append(ramka);
        }
        // Czytnik ekranu ogłasza zmianę w regionie, który już jest na stronie.
        window.setTimeout(function () { tresc.textContent = tekst; }, 50);
    }

    function nazwaPliku(odpowiedz) {
        var naglowek = odpowiedz.headers.get("Content-Disposition") || "";
        var kodowana = /filename\*\s*=\s*utf-8''([^;]+)/i.exec(naglowek);
        if (kodowana) {
            try {
                return decodeURIComponent(kodowana[1].trim());
            } catch (e) {
                console.error("Niepoprawna nazwa pliku:", kodowana[1], e);
            }
        }
        var zwykla = /filename\s*=\s*(?:"((?:[^"\\]|\\.)*)"|([^;]+))/i.exec(naglowek);
        if (zwykla) {
            return (zwykla[1] || zwykla[2] || "").replace(/\\(.)/g, "$1").trim();
        }
        return new URL(odpowiedz.url).pathname.split("/").filter(Boolean).pop() ||
            "plik";
    }

    function zapiszPlik(blob, nazwa) {
        var adres = URL.createObjectURL(blob);
        var link = document.createElement("a");
        link.href = adres;
        link.download = nazwa;
        link.hidden = true;
        document.body.append(link);
        link.click();
        link.remove();
        // Przeglądarka czyta blob dopiero po kliknięciu.
        window.setTimeout(function () { URL.revokeObjectURL(adres); }, 60000);
    }

    function zadanieFormularza(form, przycisk) {
        var dane = new FormData(form);
        if (przycisk && przycisk.name) {
            dane.append(przycisk.name, przycisk.value);
        }
        var adres = new URL(
            (przycisk && przycisk.getAttribute("formaction")) ||
                form.getAttribute("action") || window.location.href,
            document.baseURI
        );
        if ((form.getAttribute("method") || "").toLowerCase() !== "post") {
            adres.search = new URLSearchParams(dane);
            return { adres: adres, opcje: { method: "GET" } };
        }
        var multipart = form.getAttribute("enctype") === "multipart/form-data";
        return {
            adres: adres,
            opcje: {
                method: "POST",
                body: multipart ? dane : new URLSearchParams(dane)
            }
        };
    }

    // Wysyła żądanie i zapisuje plik; ``form`` to formularz albo link.
    function pobierz(form, przycisk, zadanie) {
        var stan = zablokowane.get(form);
        var sterowanie = new AbortController();
        var opuszczona = false;
        var odchodzi = false;
        function zapamietajOdejscie() {
            odchodzi = true;
        }
        function opusc() {
            opuszczona = true;
            sterowanie.abort();
        }
        window.addEventListener("beforeunload", zapamietajOdejscie);
        window.addEventListener("pagehide", opusc);

        function koniec(komunikat) {
            window.removeEventListener("pagehide", opusc);
            if (zablokowane.get(form) !== stan) {
                return; // odblokowane inaczej, np. powrotem „wstecz”
            }
            odblokuj(form);
            if (komunikat) {
                pokazKomunikat(form, przycisk, komunikat);
            }
        }

        function obsluz(odpowiedz) {
            var typ = odpowiedz.headers.get("Content-Type") || "";
            if (odpowiedz.status >= 400) {
                koniec(odpowiedz.status === 401 || odpowiedz.status === 403
                    ? BLAD_DOSTEPU
                    : BLAD);
                sterowanie.abort();
                return null;
            }
            if (odpowiedz.status === 204) {
                koniec(null);
                return null;
            }
            if (/^text\/html/i.test(typ) &&
                !odpowiedz.headers.has("Content-Disposition")) {
                // Nie plik, tylko strona (błędy formularza, komunikat). Serwer
                // trzyma jej treść dla tego adresu — wejście nie powtarza POST-u.
                // Blokada zostaje do zmiany strony.
                window.location.assign(odpowiedz.url);
                window.setTimeout(function () { koniec(null); }, ODBLOKUJ_PO_MS);
                return null;
            }
            var rozmiar = odpowiedz.headers.has("Content-Encoding")
                ? null
                : odpowiedz.headers.get("Content-Length");
            return odpowiedz.blob().then(function (blob) {
                if (rozmiar !== null && blob.size < Number(rozmiar)) {
                    throw new TypeError("Niepełny plik: " + blob.size + "/" + rozmiar);
                }
                zapiszPlik(blob, nazwaPliku(odpowiedz));
                // Szybki eksport kończy się przed drugim kliknięciem z dwóch.
                window.setTimeout(function () { koniec(null); }, 1000);
            });
        }

        fetch(zadanie.adres, Object.assign({
            headers: { [NAGLOWEK_POBIERANIA]: "1" },
            signal: sterowanie.signal
        }, zadanie.opcje)).then(obsluz).catch(function (blad) {
            // Przerwane przez przejście na inną stronę to nie błąd do zgłaszania.
            window.setTimeout(function () {
                if (!opuszczona) {
                    console.error("Pobieranie pliku nie powiodło się", blad);
                    koniec(BLAD);
                }
            }, odchodzi ? CZEKAJ_NA_ODEJSCIE_MS : 0);
        }).finally(function () {
            window.removeEventListener("beforeunload", zapamietajOdejscie);
        });
    }

    function zablokuj(form, przycisk, odcisk, skryptem) {
        var cofnij = [];
        odblokuj(form);
        usunKomunikat(form);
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
            if (przycisk && skryptem) {
                cofnij.push(stanPrzygotowywania(przycisk));
            // Kręciołek ma style w admin/submit_line.html — tylko tam.
            } else if (przycisk && przycisk.tagName === "INPUT" &&
                przycisk.closest("[data-blokada-zapisu]")) {
                var safari = /^((?!chrome|android).)*safari/i.test(navigator.userAgent);
                cofnij.push((safari ? spinnerSafari : spinnerTekstowy)(przycisk));
            }
        }, 10);
        cofnij.push(function () { window.clearTimeout(opoznienie); });
        if (skryptem) {
            return; // koniec blokady wyznacza pobierz()
        }
        var limit = window.setTimeout(function () {
            odblokuj(form);
        }, ODBLOKUJ_PO_MS);
        cofnij.push(function () { window.clearTimeout(limit); });
    }

    function wyslij(form, przycisk, odcisk, zatrzymajZwykle) {
        if (pobieranie(form, przycisk)) {
            zatrzymajZwykle();
            var zadanie = zadanieFormularza(form, przycisk);
            zablokuj(form, przycisk, odcisk, true);
            pobierz(form, przycisk, zadanie);
        } else {
            zablokuj(form, przycisk, odcisk, false);
        }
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
            wyslij(e.target, e.submitter, null, function () { e.preventDefault(); });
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
            var skryptem = false;
            wyslij(this, null, odcisk, function () { skryptem = true; });
            if (skryptem) {
                return;
            }
        }
        wyslijNatywnie.call(this);
    };

    function zwyklyKlik(e) {
        return e.button === 0 &&
            !(e.ctrlKey || e.metaKey || e.shiftKey || e.altKey);
    }

    // Linki do pliku generowanego na serwerze. Ctrl/środkowy klik i „otwórz
    // w nowej karcie” działają zwyczajnie.
    window.addEventListener("click", function (e) {
        var link = e.target instanceof Element &&
            e.target.closest("a[data-pobieranie]");
        if (!link || !zwyklyKlik(e) || e.defaultPrevented ||
            (link.target && link.target !== "_self")) {
            return;
        }
        e.preventDefault();
        zablokuj(link, link, null, true);
        pobierz(link, link, { adres: link.href, opcje: { method: "GET" } });
    });

    // Linki wykonujące operację (GET). Przechwytywanie zatrzymuje drugie
    // kliknięcie przed „confirm”, bąbelkowanie włącza blokadę po nim.
    window.addEventListener("click", function (e) {
        var link = e.target instanceof Element && e.target.closest("a");
        if (link && (zablokowaneLinki.has(link) ||
            (zablokowane.has(link) && zwyklyKlik(e)))) {
            e.preventDefault();
            e.stopImmediatePropagation();
        }
    }, true);

    window.addEventListener("click", function (e) {
        var link = e.target instanceof Element &&
            e.target.closest("a[data-jedno-klikniecie]");
        if (!link || e.defaultPrevented || !zwyklyKlik(e)) {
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
