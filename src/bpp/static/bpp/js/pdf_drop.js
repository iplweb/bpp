/*
 * Upuszczanie pliku PDF w dowolnym miejscu okna.
 *
 *   window.bpp.pdfDrop({
 *       aktywny: function () { return true; },   // czy teraz przyjmować plik
 *       napis: "Upuść plik PDF…",                 // tekst nakładki
 *       naPlik: function (file) { … }             // pierwszy plik PDF
 *   });
 *
 * Nakładkę pokazuje tylko przeciąganie PLIKÓW (nie tekstu ani obrazka ze
 * strony). Upuszczenie poza aktywnym stanem nic nie robi, ale zawsze
 * blokuje domyślną akcję przeglądarki — inaczej upuszczony PDF zastąpiłby
 * stronę z formularzem i dane by przepadły.
 *
 * Style ustawiane przez element.style (CSSOM), nie przez <style> — CSP.
 */
(function () {
    "use strict";
    window.bpp = window.bpp || {};

    function toPdf(file) {
        if (!file) return false;
        var nazwa = (file.name || "").toLowerCase();
        return file.type === "application/pdf" || nazwa.slice(-4) === ".pdf";
    }

    function przeciaganePliki(e) {
        var dt = e.dataTransfer;
        if (!dt || !dt.types) return false;
        for (var i = 0; i < dt.types.length; i++) {
            if (dt.types[i] === "Files") return true;
        }
        return false;
    }

    function zbudujNakladke(napis) {
        var el = document.createElement("div");
        el.id = "bpp-pdf-drop-nakladka";
        el.setAttribute("aria-hidden", "true");
        var s = el.style;
        s.position = "fixed";
        s.inset = "0";
        s.zIndex = "2000";
        s.display = "none";
        s.alignItems = "center";
        s.justifyContent = "center";
        s.background = "rgba(23, 121, 186, 0.15)";
        s.border = "4px dashed #1779ba";
        s.pointerEvents = "none";
        var box = document.createElement("div");
        box.style.background = "#fff";
        box.style.padding = "1.5rem 2rem";
        box.style.borderRadius = "6px";
        box.style.fontSize = "1.25rem";
        box.style.boxShadow = "0 4px 20px rgba(0,0,0,.2)";
        var ikona = document.createElement("span");
        ikona.className = "fi-page-pdf";
        ikona.style.marginRight = ".5rem";
        box.appendChild(ikona);
        box.appendChild(document.createTextNode(napis));
        el.appendChild(box);
        document.body.appendChild(el);
        return el;
    }

    window.bpp.pdfDrop = function (opcje) {
        var aktywny = opcje.aktywny || function () { return true; };
        var napis = opcje.napis ||
            (window.gettext ? window.gettext("Upuść plik PDF") : "Upuść plik PDF");
        var nakladka = null;
        var licznik = 0;

        function pokaz(widoczna) {
            if (!nakladka) nakladka = zbudujNakladke(napis);
            nakladka.style.display = widoczna ? "flex" : "none";
        }

        window.addEventListener("dragenter", function (e) {
            if (!przeciaganePliki(e)) return;
            e.preventDefault();
            licznik++;
            if (aktywny()) pokaz(true);
        });
        window.addEventListener("dragover", function (e) {
            if (!przeciaganePliki(e)) return;
            e.preventDefault();
            e.dataTransfer.dropEffect = aktywny() ? "copy" : "none";
        });
        window.addEventListener("dragleave", function (e) {
            if (!przeciaganePliki(e)) return;
            licznik = Math.max(0, licznik - 1);
            if (licznik === 0) pokaz(false);
        });
        window.addEventListener("drop", function (e) {
            if (!przeciaganePliki(e)) return;
            e.preventDefault();
            licznik = 0;
            pokaz(false);
            if (!aktywny()) return;
            var pliki = e.dataTransfer.files || [];
            for (var i = 0; i < pliki.length; i++) {
                if (toPdf(pliki[i])) {
                    opcje.naPlik(pliki[i]);
                    return;
                }
            }
            if (opcje.naZlyPlik) opcje.naZlyPlik();
        });
    };
})();
