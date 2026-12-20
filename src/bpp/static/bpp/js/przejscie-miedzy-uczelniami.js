/**
 * Pozycje „przejdź na <uczelnia>” (belka publiczna i moduł redagowania).
 *
 * Przejście wymaga POST z tokenem CSRF, a pozycje menu to zwykłe linki.
 * Link ma data-przejscie-form="<id formularza>"; kliknięcie wysyła ukryty
 * formularz z szablonu przejscie_miedzy_uczelniami/formularze.html.
 */
(function () {
  "use strict";

  document.addEventListener("click", function (e) {
    var link = e.target.closest("a[data-przejscie-form]");
    if (!link) {
      return;
    }
    var form = document.getElementById(link.getAttribute("data-przejscie-form"));
    if (!form) {
      return;
    }
    e.preventDefault();
    form.submit();
  });
})();
