// Formularz zgłoszenia osiągnięcia artystycznego (FD 697): przycisk
// „Dodaj wiersz” dokleja kolejny wiersz formsetu sklonowany z <template>
// (empty_form) i podbija TOTAL_FORMS. Klonujemy węzły i podmieniamy
// „__prefix__” w atrybutach — bez wstawiania HTML-a z tekstu. Podpowiedzi
// (select2) w nowym wierszu uruchamia django-autocomplete-light, które
// obserwuje dodawane elementy.
(function () {
    "use strict";

    function podmienPrefiks(korzen, numer) {
        korzen.querySelectorAll("*").forEach(function (element) {
            Array.prototype.forEach.call(element.attributes, function (atrybut) {
                if (atrybut.value.indexOf("__prefix__") !== -1) {
                    element.setAttribute(
                        atrybut.name,
                        atrybut.value.split("__prefix__").join(String(numer))
                    );
                }
            });
        });
    }

    document.querySelectorAll(".oa-formset").forEach(function (sekcja) {
        var prefiks = sekcja.dataset.prefix;
        var licznik = sekcja.querySelector(
            "input[name='" + prefiks + "-TOTAL_FORMS']"
        );
        var wzor = sekcja.querySelector("template.oa-formset__wzor");
        var wiersze = sekcja.querySelector(".oa-formset__wiersze");
        var przycisk = sekcja.querySelector(".oa-formset__dodaj");
        if (!licznik || !wzor || !wiersze || !przycisk) {
            return;
        }
        przycisk.addEventListener("click", function () {
            var numer = parseInt(licznik.value, 10);
            var kopia = wzor.content.cloneNode(true);
            podmienPrefiks(kopia, numer);
            wiersze.appendChild(kopia);
            licznik.value = String(numer + 1);
        });
    });
})();
