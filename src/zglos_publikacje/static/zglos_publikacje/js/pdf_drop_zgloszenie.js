/*
 * „Zgłoś publikację”, krok „Dane o publikacji”: plik PDF upuszczony na okno
 * albo wybrany w polu „Pliki PDF” idzie do GROBID-a (widok pdf-metadane),
 * a odczytane dane (przy DOI uzupełnione z PBN i CrossRef) wypełniają PUSTE
 * pola formularza. Pól wpisanych przez zgłaszającego nie nadpisujemy.
 * Autorów uczelni rozpoznanych w BPP serwer zapamiętuje dla kroku „Autorzy”.
 *
 * Upuszczony plik dokładamy też do pola „Pliki PDF”, więc trafia do
 * zgłoszenia jak wybrany ręcznie. Przy otwartym dostępie tego pola nie ma
 * (zgłoszenie nie przyjmuje plików) — wtedy plik służy tylko do odczytu danych.
 */
(function () {
    "use strict";

    var skrypt = document.currentScript;
    var url = skrypt.dataset.url;
    var prefix = skrypt.dataset.prefix;
    var status = document.getElementById("zglos-pdf-status");
    var formularz = document.getElementById("form-container");
    if (!url || !formularz || !window.bpp || !window.bpp.pdfDrop) return;

    var ETYKIETY = {
        tytul_oryginalny: "tytuł",
        rok: "rok",
        strona_www: "link (DOI)",
        wydawnictwo_nadrzedne_tekst: "wydawnictwo nadrzędne"
    };

    function pole(nazwa) {
        return formularz.querySelector("[name='" + prefix + "-" + nazwa + "']");
    }

    function csrf() {
        var el = formularz.querySelector("input[name='csrfmiddlewaretoken']");
        return el ? el.value : "";
    }

    function pokaz(klasa, tekst, kolko) {
        status.className = "callout " + klasa;
        status.textContent = "";
        if (kolko) {
            // Kręcące się kółko na czas odczytu (styl w step_dane.html).
            var k = document.createElement("span");
            k.className = "zglos-pdf-kolko";
            k.setAttribute("aria-hidden", "true");
            status.appendChild(k);
        }
        status.appendChild(document.createTextNode(tekst));
    }

    function dolaczDoPlikow(file) {
        var input = pole("pliki");
        if (!input) return false;
        var dt = new DataTransfer();
        for (var i = 0; i < input.files.length; i++) {
            var f = input.files[i];
            // Ten sam plik upuszczony drugi raz — nie dubluj.
            if (f.name === file.name && f.size === file.size) continue;
            dt.items.add(f);
        }
        dt.items.add(file);
        input.files = dt.files;
        return true;
    }

    function wypelnij(pola) {
        var wpisane = [];
        var pominiete = [];
        Object.keys(pola).forEach(function (nazwa) {
            var el = pole(nazwa);
            if (!el) return;
            var wartosc = String(pola[nazwa]);
            if (el.value.trim() === "") {
                el.value = wartosc;
                el.dispatchEvent(new Event("change", { bubbles: true }));
                wpisane.push(ETYKIETY[nazwa] || nazwa);
            } else if (el.value.trim() !== wartosc) {
                pominiete.push(ETYKIETY[nazwa] || nazwa);
            }
        });
        return { wpisane: wpisane, pominiete: pominiete };
    }

    function odczytaj(file, dolaczony) {
        pokaz("secondary", "Odczytuję dane z pliku „" + file.name + "”…", true);
        var dane = new FormData();
        dane.append("plik", file);
        fetch(url, {
            method: "POST",
            body: dane,
            credentials: "same-origin",
            headers: { "X-CSRFToken": csrf() }
        })
            .then(function (r) { return r.json(); })
            .then(function (odp) {
                if (!odp.ok) {
                    pokaz("warning", odp.blad || "Nie udało się odczytać pliku.");
                    return;
                }
                var w = wypelnij(odp.pola || {});
                var zdania = [];
                if (w.wpisane.length) {
                    zdania.push("Uzupełniono z pliku: " + w.wpisane.join(", ") +
                        ". Sprawdź, czy dane są poprawne.");
                } else if (!w.pominiete.length) {
                    zdania.push("Nie udało się odczytać danych z tego pliku — " +
                        "uzupełnij pola ręcznie.");
                }
                if (w.pominiete.length) {
                    zdania.push("Pola wypełnione wcześniej zostawiono bez zmian: " +
                        w.pominiete.join(", ") + ".");
                }
                if (odp.zrodla && odp.zrodla.length) {
                    zdania.push("Brakujące dane pobrano po DOI z: " +
                        odp.zrodla.join(", ") + ".");
                }
                var bpp = odp.autorzy_bpp || [];
                var spoza = odp.autorzy_spoza_bpp || [];
                if (bpp.length || spoza.length) {
                    var o = [];
                    if (bpp.length) {
                        o.push("rozpoznani w bazie: " + bpp.join(", ") +
                            " (sprawdź jednostki i dyscypliny)");
                    }
                    if (spoza.length) {
                        o.push("spoza bazy: " + spoza.join(", ") +
                            " (sprawdź imiona i nazwiska)");
                    }
                    zdania.push("Autorów z pliku wpiszemy w następnym kroku, " +
                        "w kolejności z pliku — " + o.join("; ") + ".");
                }
                if (dolaczony === true) {
                    zdania.push("Plik dołączono do zgłoszenia.");
                } else if (dolaczony === false && !pole("pliki")) {
                    zdania.push("Przy otwartym dostępie plików nie dołączamy " +
                        "do zgłoszenia — wystarczy link do publikacji.");
                }
                pokaz(w.wpisane.length ? "success" : "secondary", zdania.join(" "));
            })
            .catch(function () {
                pokaz("warning", "Nie udało się odczytać pliku — uzupełnij dane ręcznie.");
            });
    }

    window.bpp.pdfDrop({
        napis: "Upuść plik PDF — dołączymy go i uzupełnimy dane",
        naPlik: function (file) {
            odczytaj(file, dolaczDoPlikow(file));
        },
        naZlyPlik: function () {
            pokaz("warning", "Upuszczony plik nie jest plikiem PDF.");
        }
    });

    // Przycisk „Wskaż plik PDF” w podpowiedzi — to samo co upuszczenie pliku.
    var wybierz = document.getElementById("zglos-pdf-wybierz");
    var wskaz = document.getElementById("zglos-pdf-wskaz");
    if (wybierz && wskaz) {
        wskaz.addEventListener("click", function () { wybierz.click(); });
        wybierz.addEventListener("change", function () {
            var file = wybierz.files[0];
            wybierz.value = "";
            if (!file) return;
            if (!/\.pdf$/i.test(file.name) && file.type !== "application/pdf") {
                pokaz("warning", "Wybrany plik nie jest plikiem PDF.");
                return;
            }
            odczytaj(file, dolaczDoPlikow(file));
        });
    }

    // Plik wybrany ręcznie w polu „Pliki PDF” — odczytaj pierwszy PDF.
    var input = pole("pliki");
    if (input) {
        input.addEventListener("change", function () {
            for (var i = 0; i < input.files.length; i++) {
                if (/\.pdf$/i.test(input.files[i].name)) {
                    odczytaj(input.files[i], null);
                    return;
                }
            }
        });
    }
})();
