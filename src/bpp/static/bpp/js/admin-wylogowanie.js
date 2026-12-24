/**
 * Link „Wyloguj” w module redagowania (menu i pasek użytkownika).
 *
 * Wylogowanie wymaga POST (Django 5+), a menu admin_tools umie tylko zwykłe
 * linki. Pozycja ma więc href="#wyloguj", a kliknięcie wysyła ukryty
 * formularz #logout-form z admin/base.html.
 */
(function () {
  "use strict";

  document.addEventListener("click", function (e) {
    var link = e.target.closest('a[href="#wyloguj"]');
    var form = document.getElementById("logout-form");
    if (!link || !form) {
      return;
    }
    e.preventDefault();
    form.submit();
  });
})();
