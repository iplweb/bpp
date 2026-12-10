/*
 * Google Analytics (google_analytics.html) — konfiguracja gtag. ID usługi
 * z atrybutu data-ga-id tego <script>; sam gtag.js ładuje osobny <script
 * async> z googletagmanager.com.
 */
window.dataLayer = window.dataLayer || [];
function gtag() {
    window.dataLayer.push(arguments);
}
gtag("js", new Date());
(function () {
    var skrypt = document.currentScript;
    var id = skrypt && skrypt.getAttribute("data-ga-id");
    if (id) {
        gtag("config", id);
    }
})();
