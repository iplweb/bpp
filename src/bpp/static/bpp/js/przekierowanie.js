/*
 * Przekierowanie przeglądarki na adres z atrybutu data-adres tego <script>
 * (np. deklaracja dostępności pod zewnętrznym adresem uczelni). Adres
 * przechodzi wcześniej przez filtr bezpieczny_url.
 */
(function () {
    var skrypt = document.currentScript;
    var adres = skrypt && skrypt.getAttribute("data-adres");
    if (adres) {
        window.location.href = adres;
    }
})();
