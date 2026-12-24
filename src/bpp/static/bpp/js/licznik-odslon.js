/*
 * Licznik odsłon Umami (umami.html). Adres skryptu Umami i identyfikator
 * strony są w data-* tego <script>. Skrypt Umami dokładamy stąd, a nie
 * z szablonu: dzięki temu nigdy nie ruszy bez filtra poniżej. Gdy Umami nie
 * odpowiada, strona działa dalej, tylko bez liczenia.
 */
(function () {
    var skrypt = document.currentScript;
    if (!skrypt || !skrypt.dataset.skrypt || !skrypt.dataset.idStrony) {
        return;
    }
    var ustawienia = skrypt.dataset;

    // Umami skraca adres poprzedniej strony BPP do samej ścieżki („/…”).
    // Usuwamy ją: mogła to być strona z tokenem w ścieżce (np. reset hasła).
    window.bppLicznikPrzedWyslaniem = function (typ, dane) {
        if (dane && typeof dane.referrer === "string"
                && dane.referrer.charAt(0) === "/") {
            return Object.assign({}, dane, {referrer: ""});
        }
        return dane;
    };

    function zaladuj() {
        var umami = document.createElement("script");
        umami.src = ustawienia.skrypt;
        umami.async = true;
        umami.setAttribute("data-website-id", ustawienia.idStrony);
        // Bez parametrów i kotwic adresów (także odsyłających): bywają tam
        // wyszukiwane frazy.
        umami.setAttribute("data-exclude-search", "true");
        umami.setAttribute("data-exclude-hash", "true");
        umami.setAttribute("data-before-send", "bppLicznikPrzedWyslaniem");
        document.head.appendChild(umami);
    }

    // Strona przygotowana z wyprzedzeniem liczy się dopiero po otwarciu.
    if (document.prerendering) {
        document.addEventListener("prerenderingchange", zaladuj, {once: true});
    } else {
        zaladuj();
    }
})();
