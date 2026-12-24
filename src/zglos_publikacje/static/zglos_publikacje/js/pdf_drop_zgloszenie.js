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

    // FD 669: teksty po polsku jako msgid; po angielsku z katalogu
    // jsi18n-en.js (window.gettext). ``wstaw`` — jak ``interpolate`` Django.
    function _(tekst) {
        return window.gettext ? window.gettext(tekst) : tekst;
    }

    function wstaw(tekst, wartosci) {
        return tekst.replace(/%\((\w+)\)s/g, function (cale, klucz) {
            return klucz in wartosci ? String(wartosci[klucz]) : cale;
        });
    }

    var skrypt = document.currentScript;
    var url = skrypt.dataset.url;
    var prefix = skrypt.dataset.prefix;
    var status = document.getElementById("zglos-pdf-status");
    var formularz = document.getElementById("form-container");
    if (!url || !formularz || !window.bpp || !window.bpp.pdfDrop ||
        !window.bpp.pdfPostep) return;

    var ETYKIETY = {
        tytul_oryginalny: _("tytuł"),
        rok: _("rok"),
        strona_www: _("link (DOI)"),
        wydawnictwo_nadrzedne_tekst: _("wydawnictwo nadrzędne")
    };

    function pole(nazwa) {
        return formularz.querySelector("[name='" + prefix + "-" + nazwa + "']");
    }

    function csrf() {
        var el = formularz.querySelector("input[name='csrfmiddlewaretoken']");
        return el ? el.value : "";
    }

    function pokaz(klasa, tekst) {
        status.className = "callout " + klasa;
        status.textContent = tekst;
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
        var dane = new FormData();
        dane.append("plik", file);
        // Pasek wysyłania, potem „Plik wysłany — analizuję…” (pdf_postep.js).
        window.bpp.pdfPostep.wyslij({
            url: url,
            dane: dane,
            csrf: csrf(),
            widok: window.bpp.pdfPostep.widok(status, "callout secondary"),
            nazwa: file.name
        })
            .then(function (odp) {
                if (!odp.ok) {
                    pokaz("warning", odp.blad || _("Nie udało się odczytać pliku."));
                    return;
                }
                var w = wypelnij(odp.pola || {});
                var zdania = [];
                if (w.wpisane.length) {
                    zdania.push(wstaw(_("Uzupełniono z pliku: %(pola)s. " +
                        "Sprawdź, czy dane są poprawne."), {
                        pola: w.wpisane.join(", ")
                    }));
                } else if (!w.pominiete.length) {
                    zdania.push(_("Nie udało się odczytać danych z tego pliku — " +
                        "uzupełnij pola ręcznie."));
                }
                if (w.pominiete.length) {
                    zdania.push(wstaw(_("Pola wypełnione wcześniej " +
                        "zostawiono bez zmian: %(pola)s."), {
                        pola: w.pominiete.join(", ")
                    }));
                }
                if (odp.zrodla && odp.zrodla.length) {
                    zdania.push(wstaw(_("Brakujące dane pobrano po DOI " +
                        "z: %(zrodla)s."), { zrodla: odp.zrodla.join(", ") }));
                }
                var bpp = odp.autorzy_bpp || [];
                var spoza = odp.autorzy_spoza_bpp || [];
                if (bpp.length || spoza.length) {
                    var o = [];
                    if (bpp.length) {
                        o.push(wstaw(_("rozpoznani w bazie: %(autorzy)s " +
                            "(sprawdź jednostki i dyscypliny)"), {
                            autorzy: bpp.join(", ")
                        }));
                    }
                    if (spoza.length) {
                        o.push(wstaw(_("spoza bazy: %(autorzy)s " +
                            "(sprawdź imiona i nazwiska)"), {
                            autorzy: spoza.join(", ")
                        }));
                    }
                    zdania.push(wstaw(_("Autorów z pliku wpiszemy " +
                        "w następnym kroku, w kolejności z pliku — %(autorzy)s."), {
                        autorzy: o.join("; ")
                    }));
                }
                if (dolaczony === true) {
                    zdania.push(_("Plik dołączono do zgłoszenia."));
                } else if (dolaczony === false && !pole("pliki")) {
                    zdania.push(_("Przy otwartym dostępie plików nie dołączamy " +
                        "do zgłoszenia — wystarczy link do publikacji."));
                }
                pokaz(w.wpisane.length ? "success" : "secondary", zdania.join(" "));
            })
            .catch(function () {
                pokaz("warning",
                    _("Nie udało się odczytać pliku — uzupełnij dane ręcznie."));
            });
    }

    window.bpp.pdfDrop({
        napis: _("Upuść plik PDF — dołączymy go i uzupełnimy dane"),
        naPlik: function (file) {
            odczytaj(file, dolaczDoPlikow(file));
        },
        naZlyPlik: function () {
            pokaz("warning", _("Upuszczony plik nie jest plikiem PDF."));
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
                pokaz("warning", _("Wybrany plik nie jest plikiem PDF."));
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
