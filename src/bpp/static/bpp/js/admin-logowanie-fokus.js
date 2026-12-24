/**
 * Fokus na polu loginu na stronie logowania panelu /admin/ (admin/login.html)
 * i na polu kodu w drugim kroku (dwuskladnikowe/drugi_krok_admin.html).
 *
 * Na window.load, nie DOMContentLoaded: do tego czasu strona bywa
 * ukryta (anti-FOUC z admin/base_site.html), a ukryte pole nie przyjmie fokusu.
 */
window.addEventListener("load", function () {
  "use strict";
  var pole = document.getElementById("id_username") ||
    document.querySelector("#id_kod[autofocus]");
  // Nie zabieraj fokusu komuś, kto już zaczął wypełniać formularz.
  if (pole && (!document.activeElement || document.activeElement === document.body)) {
    pole.focus();
  }
});
