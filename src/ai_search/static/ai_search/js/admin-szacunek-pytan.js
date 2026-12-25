/**
 * Formularz uczelni, zakładka „AI”: przy limitach widać szacunek liczby pytań
 * tylko dla modelu wybranego na liście; zmiana modelu zmienia szacunek.
 *
 * Szacunki wszystkich modeli wypisuje serwer (admin_inlines.py),
 * ukryte atrybutem `hidden`.
 */
(function () {
  "use strict";

  function pokaz(lista) {
    lista
      .closest(".inline-related")
      .querySelectorAll("[data-ai-szacunek]")
      .forEach(function (szacunek) {
        szacunek.hidden = szacunek.dataset.aiSzacunek !== lista.value;
      });
  }

  document.addEventListener("change", function (e) {
    if (e.target.matches("select[data-ai-model]")) pokaz(e.target);
  });

  // Przeglądarka po odświeżeniu strony potrafi przywrócić niezapisany wybór.
  window.addEventListener("pageshow", function () {
    document.querySelectorAll("select[data-ai-model]").forEach(pokaz);
  });
})();
