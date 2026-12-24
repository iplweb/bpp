/*
 * Kreator zgłoszenia publikacji — krok „rodzaj”
 * (zglos_publikacje/step_rodzaj.html): kafelki wybierane myszą i klawiaturą,
 * odsłaniane po weryfikacji ALTCHA.
 */
(function() {
    var tiles = document.querySelectorAll('.tile-card');
    var form = document.getElementById('form-container');
    tiles.forEach(function(tile) {
        tile.addEventListener('click', function() {
            var radio = tile.querySelector('input[type="radio"]');
            if (radio) {
                radio.checked = true;
                form.submit();
            }
        });

        tile.addEventListener('keydown', function(e) {
            if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                var radio = tile.querySelector('input[type="radio"]');
                if (radio) {
                    radio.checked = true;
                    form.submit();
                }
            }

            var currentIndex = Array.prototype.indexOf.call(tiles, tile);
            var newIndex;
            if (e.key === 'ArrowRight' || e.key === 'ArrowDown') {
                e.preventDefault();
                newIndex = (currentIndex + 1) % tiles.length;
                tiles[newIndex].focus();
            } else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') {
                e.preventDefault();
                newIndex = (currentIndex - 1 + tiles.length) % tiles.length;
                tiles[newIndex].focus();
            }
        });
    });

    // Gating ALTCHA: kafelki (w .zglos-gated) odsłaniamy dopiero po
    // statechange:verified. Odsłanianie jednokierunkowe — raz revealed
    // zostaje (expired/error nie chowa; refetchonexpire liczy nowy PoW,
    // a serwer i tak odrzuci POST na wygasłym challenge).
    var gated = document.querySelector('.zglos-gated');
    var widget = document.querySelector('altcha-widget');
    if (gated && widget) {
        var reveal = function() { gated.classList.add('revealed'); };
        widget.addEventListener('statechange', function(e) {
            if (e.detail && e.detail.state === 'verified') {
                reveal();
            }
        });
        // Pas bezpieczeństwa na wyścig „verified przed listenerem":
        // jeśli hidden input ALTCHA jest już wypełniony, odsłoń od razu.
        // Pole nazywa się `captcha` (AltchaField), więc input ma
        // id="id_captcha" i jest rodzeństwem elementu altcha-widget.
        var hidden = document.getElementById('id_captcha');
        if (hidden && hidden.value) {
            reveal();
        }
    }
})();
