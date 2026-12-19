/*
 * Importer publikacji: PDF upuszczony w dowolnym miejscu okna startuje import
 * przez dostawcę „Plik PDF” (GROBID). Plik trafia do ukrytego formularza
 * #importer-pdf-drop-form (index.html), który HTMX wysyła do FetchView —
 * dalej jak po kliknięciu „Odczytaj dane z PDF”.
 *
 * Aktywne tylko na stronie wyboru źródła i w kroku 1 (formularz dowolnego
 * dostawcy); w środku importu upuszczenie nic nie robi.
 *
 * Obie wysyłki PDF (upuszczenie i formularz kafelka „Plik PDF”,
 * #importer-pdf-form) pokazują nad kreatorem pasek wysyłania, a po nim stan
 * „Plik wysłany — analizuję…” do odpowiedzi serwera (pdf_postep.js).
 * HTMX wysyła sam; podpinamy się pod jego XMLHttpRequest w htmx:beforeSend.
 */
(function () {
    "use strict";

    // FD 745: teksty po polsku jako msgid; po angielsku z katalogu
    // jsi18n-en.js (window.gettext).
    function _(tekst) {
        return window.gettext ? window.gettext(tekst) : tekst;
    }

    var form = document.getElementById("importer-pdf-drop-form");
    var postep = document.getElementById("importer-pdf-postep");
    if (!form || !window.bpp || !window.bpp.pdfDrop) return;

    if (postep && window.bpp.pdfPostep) {
        document.addEventListener("htmx:beforeSend", function (e) {
            // data-pdf-postep: #importer-pdf-form (kafelek) i
            // #importer-pdf-drop-form (upuszczenie).
            var zrodlo = e.detail.elt.closest("[data-pdf-postep]");
            if (!zrodlo) return;
            var plik = zrodlo.querySelector("input[name='plik']");
            if (!plik || !plik.files.length) return;
            var widok = window.bpp.pdfPostep.widok(postep, "callout secondary");
            var xhr = e.detail.xhr;
            window.bpp.pdfPostep.sledz(xhr, widok, plik.files[0].name);
            // loadend przychodzi też po błędzie, przerwaniu i timeoucie.
            xhr.addEventListener("loadend", function () { widok.ukryj(); });
            if (window.bpp.scrollToVisible) window.bpp.scrollToVisible(postep);
        });
    }

    function aktywny() {
        return !!document.querySelector(
            "#importer-wizard #provider-tile-grid, " +
            "#importer-wizard .importer-chosen-source"
        );
    }

    // Kontekst zgłoszenia publikacji (FD#443, FD#482): z pól kroku 1, a na
    // stronie kafelków — z parametrów adresu.
    function kontekst(nazwa) {
        var pole = document.querySelector(
            "#importer-wizard input[name='" + nazwa + "']"
        );
        if (pole && pole.value) return pole.value;
        return new URLSearchParams(window.location.search).get(nazwa) || "";
    }

    window.bpp.pdfDrop({
        aktywny: aktywny,
        napis: _("Upuść plik PDF, aby odczytać z niego dane publikacji"),
        naPlik: function (file) {
            var dt = new DataTransfer();
            dt.items.add(file);
            form.querySelector("input[name='plik']").files = dt.files;
            form.querySelector("input[name='zgloszenie']").value =
                kontekst("zgloszenie");
            form.querySelector("input[name='zgloszenia_filtry']").value =
                kontekst("zgloszenia_filtry");
            window.htmx.trigger(form, "submit");
        },
        naZlyPlik: function () {
            var wizard = document.getElementById("importer-wizard");
            var stary = document.getElementById("importer-pdf-drop-blad");
            if (stary) stary.remove();
            var box = document.createElement("div");
            box.id = "importer-pdf-drop-blad";
            box.className = "callout warning";
            box.setAttribute("role", "alert");
            box.textContent = _("Upuszczony plik nie jest plikiem PDF.");
            wizard.insertBefore(box, wizard.firstChild);
        }
    });
})();
