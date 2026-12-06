/*
 * „Zgłoś publikację”, pierwszy ekran „Masz plik PDF pracy?”: plik upuszczony
 * na okno albo wskazany przyciskiem idzie do widoku pdf-start. Serwer
 * odczytuje dane (GROBID, potem PBN i CrossRef), zachowuje plik jako
 * załącznik zgłoszenia i odsyła adres ekranu „Sprawdź dane”, na który
 * przechodzimy. Przy błędzie zostajemy tu z komunikatem — zawsze można
 * wybrać „Nie mam pliku PDF — wypełnię ręcznie”.
 */
(function () {
    "use strict";

    var skrypt = document.currentScript;
    var url = skrypt.dataset.url;
    var status = document.getElementById("zglos-pdf-status");
    var formularz = document.getElementById("form-container");
    var wybierz = document.getElementById("zglos-pdf-wybierz");
    var wskaz = document.getElementById("zglos-pdf-wskaz");
    if (!url || !formularz || !wskaz || !window.bpp || !window.bpp.pdfDrop) return;

    var trwa = false;

    function csrf() {
        var el = formularz.querySelector("input[name='csrfmiddlewaretoken']");
        return el ? el.value : "";
    }

    function pokaz(klasa, tekst, kolko) {
        status.className = "callout " + klasa;
        status.textContent = "";
        if (kolko) {
            var k = document.createElement("span");
            k.className = "zglos-pdf-kolko";
            k.setAttribute("aria-hidden", "true");
            status.appendChild(k);
        }
        status.appendChild(document.createTextNode(tekst));
    }

    function koniec() {
        trwa = false;
        wskaz.disabled = false;
    }

    function wyslij(file) {
        if (trwa) return;
        trwa = true;
        wskaz.disabled = true;
        pokaz("secondary", "Odczytuję dane z pliku „" + file.name + "”. " +
            "To może potrwać kilkanaście sekund…", true);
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
                if (odp.ok && odp.dalej) {
                    pokaz("success", "Odczytano plik „" + file.name + "”. " +
                        "Przechodzę do sprawdzenia danych…", true);
                    window.location.assign(odp.dalej);
                    return;
                }
                koniec();
                pokaz("warning", odp.blad || "Nie udało się odczytać pliku.");
            })
            .catch(function () {
                koniec();
                pokaz("warning", "Nie udało się odczytać pliku — spróbuj " +
                    "ponownie albo wypełnij zgłoszenie ręcznie.");
            });
    }

    window.bpp.pdfDrop({
        aktywny: function () { return !trwa; },
        napis: "Upuść plik PDF — odczytamy dane i dołączymy plik do zgłoszenia",
        naPlik: wyslij,
        naZlyPlik: function () {
            pokaz("warning", "Upuszczony plik nie jest plikiem PDF.");
        }
    });

    wskaz.addEventListener("click", function () { wybierz.click(); });
    wybierz.addEventListener("change", function () {
        var file = wybierz.files[0];
        wybierz.value = "";
        if (!file) return;
        if (!/\.pdf$/i.test(file.name) && file.type !== "application/pdf") {
            pokaz("warning", "Wybrany plik nie jest plikiem PDF.");
            return;
        }
        wyslij(file);
    });
})();
