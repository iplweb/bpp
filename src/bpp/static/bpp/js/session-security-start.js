/*
 * django-session-security dla zalogowanych (base.html): ostrzeżenie przed
 * wygaśnięciem sesji. Parametry z atrybutów data-* tego <script>; globalne
 * sessionSecurity i messageAlertSound — jak w dawnym skrypcie inline.
 */
/* exported sessionSecurity, messageAlertSound */
var sessionSecurity = (function () {
    var skrypt = document.currentScript;
    if (!skrypt || !window.yourlabs || !window.yourlabs.SessionSecurity) {
        return null;
    }
    return new window.yourlabs.SessionSecurity({
        pingUrl: skrypt.getAttribute("data-ping-url"),
        warnAfter: parseInt(skrypt.getAttribute("data-warn-after"), 10),
        expireAfter: parseInt(skrypt.getAttribute("data-expire-after"), 10),
        confirmFormDiscard: false,
        // Po wygaśnięciu GET na ten sam adres (middleware wyloguje) zamiast
        // location.reload(), które na stronie z POST-u wysyła formularz
        // jeszcze raz, a przeglądarka pyta o zgodę i zostawia dane na ekranie.
        returnToUrl: window.location.href.split("#")[0],
    });
})();

var messageAlertSound = null;
