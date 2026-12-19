/*
 * Postęp wysyłania pliku PDF do odczytu danych (GROBID).
 *
 * Wysyłka idzie przez XMLHttpRequest, bo tylko on daje postęp WYSYŁANIA
 * (xhr.upload.onprogress) — fetch tego nie potrafi. Dwa stany:
 *
 *   1. „Wysyłam plik…” — pasek z procentem (pasek nieokreślony, gdy
 *      przeglądarka nie zna rozmiaru: lengthComputable === false),
 *   2. „Plik wysłany — analizuję dane z pliku…” — kółko do odpowiedzi
 *      serwera (GROBID przy pierwszym pliku po starcie potrafi myśleć
 *      kilkanaście sekund).
 *
 *   var widok = window.bpp.pdfPostep.widok(kontener, "callout secondary");
 *   window.bpp.pdfPostep.wyslij({url, dane, csrf, widok, nazwa})
 *       .then(function (odpowiedzJson) { … })  // też przy 4xx/5xx z JSON-em
 *       .catch(function () { … });            // brak JSON-a albo sieć
 *
 *   // Żądanie wysyłane przez kogoś innego (HTMX):
 *   window.bpp.pdfPostep.sledz(xhr, widok, nazwa);
 *
 * Tekst stanu zmienia się w kontenerze z aria-live="polite" tylko przy
 * zmianie stanu; procent jest aria-hidden, a czytnik ekranu dostaje go
 * z role="progressbar" + aria-valuenow. Wygląd: _wizard_forms.scss
 * (.bpp-pdf-postep). Szerokość paska przez CSSOM (element.style) — CSP.
 */
(function () {
    "use strict";
    window.bpp = window.bpp || {};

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

    function el(tag, klasa) {
        var e = document.createElement(tag);
        if (klasa) e.className = klasa;
        return e;
    }

    function kolko() {
        var k = el("span", "zglos-pdf-kolko");
        k.setAttribute("aria-hidden", "true");
        return k;
    }

    function widok(kontener, klasa) {
        var tekst = null;
        var procent = null;
        var pasek = null;
        var wypelnienie = null;

        function zacznij() {
            if (klasa) kontener.className = klasa;
            kontener.hidden = false;
            kontener.textContent = "";
            var box = el("div", "bpp-pdf-postep");
            tekst = el("p", "bpp-pdf-postep__tekst");
            box.appendChild(tekst);
            kontener.appendChild(box);
            return box;
        }

        return {
            wysylanie: function (nazwa) {
                var box = zacznij();
                box.classList.add("bpp-pdf-postep--wysylanie");
                tekst.appendChild(document.createTextNode(
                    wstaw(_("Wysyłam plik „%(plik)s”… "), { plik: nazwa })));
                procent = el("span", "bpp-pdf-postep__procent");
                procent.setAttribute("aria-hidden", "true");
                tekst.appendChild(procent);
                pasek = el("div",
                    "bpp-pdf-postep__pasek bpp-pdf-postep__pasek--nieokreslony");
                pasek.setAttribute("role", "progressbar");
                pasek.setAttribute("aria-label", _("Wysyłanie pliku"));
                pasek.setAttribute("aria-valuemin", "0");
                pasek.setAttribute("aria-valuemax", "100");
                wypelnienie = el("div", "bpp-pdf-postep__wypelnienie");
                pasek.appendChild(wypelnienie);
                box.appendChild(pasek);
            },
            postep: function (znanyRozmiar, wyslano, razem) {
                if (!pasek) return;
                if (!znanyRozmiar || !razem) {
                    pasek.classList.add("bpp-pdf-postep__pasek--nieokreslony");
                    pasek.removeAttribute("aria-valuenow");
                    wypelnienie.style.width = "";
                    procent.textContent = "";
                    return;
                }
                var p = Math.min(100, Math.round((wyslano / razem) * 100));
                pasek.classList.remove("bpp-pdf-postep__pasek--nieokreslony");
                pasek.setAttribute("aria-valuenow", String(p));
                wypelnienie.style.width = p + "%";
                procent.textContent = p + "%";
            },
            analiza: function (nazwa) {
                var box = zacznij();
                box.classList.add("bpp-pdf-postep--analiza");
                pasek = null;
                tekst.appendChild(kolko());
                var mocne = el("strong");
                mocne.textContent = wstaw(
                    _("Plik wysłany — analizuję dane z pliku „%(plik)s”…"),
                    { plik: nazwa });
                tekst.appendChild(mocne);
                tekst.appendChild(document.createTextNode(
                    " " + _("To może potrwać kilkanaście sekund.")));
            },
            ukryj: function () {
                pasek = null;
                kontener.textContent = "";
                kontener.hidden = true;
            }
        };
    }

    // Podpina pasek pod żądanie. Musi być wołane PRZED xhr.send() —
    // nasłuchy xhr.upload dodane później przeglądarka może pominąć.
    function sledz(xhr, w, nazwa) {
        w.wysylanie(nazwa);
        xhr.upload.addEventListener("progress", function (e) {
            w.postep(e.lengthComputable, e.loaded, e.total);
        });
        xhr.upload.addEventListener("load", function () {
            w.analiza(nazwa);
        });
    }

    // POST pliku z postępem. Promise dostaje JSON odpowiedzi niezależnie od
    // statusu (serwer opisuje błąd w polu „blad”, jak dotąd przy fetch);
    // odrzucenie — brak JSON-a (np. 403 CSRF, 413 z nginx) albo błąd sieci.
    function wyslij(o) {
        return new Promise(function (resolve, reject) {
            var xhr = new XMLHttpRequest();
            xhr.open("POST", o.url);
            xhr.setRequestHeader("X-CSRFToken", o.csrf || "");
            if (o.widok) sledz(xhr, o.widok, o.nazwa);
            xhr.addEventListener("load", function () {
                var odp;
                try {
                    odp = JSON.parse(xhr.responseText);
                } catch (e) {
                    reject(e);
                    return;
                }
                resolve(odp);
            });
            ["error", "abort", "timeout"].forEach(function (zdarzenie) {
                xhr.addEventListener(zdarzenie, function () {
                    reject(new Error("Wysyłanie pliku przerwane: " + zdarzenie));
                });
            });
            xhr.send(o.dane);
        });
    }

    window.bpp.pdfPostep = { widok: widok, sledz: sledz, wyslij: wyslij };
})();
