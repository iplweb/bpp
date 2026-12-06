/*
 * Importer publikacji: PDF upuszczony w dowolnym miejscu okna startuje import
 * przez dostawcę „Plik PDF” (GROBID). Plik trafia do ukrytego formularza
 * #importer-pdf-drop-form (index.html), który HTMX wysyła do FetchView —
 * dalej jak po kliknięciu „Odczytaj dane z PDF”.
 *
 * Aktywne tylko na stronie wyboru źródła i w kroku 1 (formularz dowolnego
 * dostawcy); w środku importu upuszczenie nic nie robi.
 */
(function () {
    "use strict";

    var form = document.getElementById("importer-pdf-drop-form");
    if (!form || !window.bpp || !window.bpp.pdfDrop) return;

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
        napis: "Upuść plik PDF, aby odczytać z niego dane publikacji",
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
            box.textContent = "Upuszczony plik nie jest plikiem PDF.";
            wizard.insertBefore(box, wizard.firstChild);
        }
    });
})();
