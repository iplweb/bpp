/**
 * Ostrzeżenie o wygasającej sesji (django-session-security) w panelu /admin/.
 *
 * Konfiguracja z data-* elementu <script id="bpp-session-security">
 * (admin/base.html); klasa yourlabs.SessionSecurity pochodzi
 * z bpp/session_security/script_patched.js, ładowanego wcześniej.
 * Skrypt stoi za dialogiem #session_security_warning, więc ten już istnieje.
 */
(function () {
  "use strict";

  var el = document.getElementById("bpp-session-security");
  if (!el || !window.yourlabs || !window.yourlabs.SessionSecurity) {
    return;
  }
  var dane = el.dataset;

  // Bootstrap a SessionSecurity instance as the sessionSecurity global variable
  window.sessionSecurity = new window.yourlabs.SessionSecurity({
    pingUrl: dane.pingUrl,
    warnAfter: parseInt(dane.warnAfter, 10),
    expireAfter: parseInt(dane.expireAfter, 10),
    confirmFormDiscard: dane.confirmFormDiscard,
  });
})();
