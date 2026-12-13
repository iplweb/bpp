/* Kolorowanie składni DjangoQL w warunkach reguł kolekcji DSpace
 * (tabelka na zakładce „DSpace” uczelni, lista reguł). Tokenizer i klasy
 * dql-tok-* z djangoql/js/highlight.js — te same co w pasku wyszukiwania.
 * renderHtml escapuje każdą wartość tokenu, więc wstawka jest bezpieczna. */
(function () {
  "use strict";

  function podswietl() {
    var H = window.DjangoQLHighlight;
    if (!H) {
      return;
    }
    var elementy = document.querySelectorAll("code.dql-zapytanie");
    for (var i = 0; i < elementy.length; i++) {
      var el = elementy[i];
      if (el.dataset.podswietlone) {
        continue;
      }
      // xss-ok: renderHtml escapuje każdą wartość tokenu (klasy to stałe typy).
      el.innerHTML = H.renderHtml(el.textContent);
      el.dataset.podswietlone = "1";
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", podswietl);
  } else {
    podswietl();
  }
})();
