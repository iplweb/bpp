/*
 * Kreator zgłoszenia publikacji — krok „forma dostępu”
 * (zglos_publikacje/step_forma_dostepu.html): kafelki wybierane myszą
 * i klawiaturą; wybór od razu wysyła formularz.
 */
(function() {
    var tiles = document.querySelectorAll('.tile-card:not(.tile-back)');
    var form = document.getElementById('form-container');

    tiles.forEach(function(tile) {
        // Click handler
        tile.addEventListener('click', function() {
            var radio = tile.querySelector('input[type="radio"]');
            if (radio) {
                radio.checked = true;
                form.submit();
            }
        });

        // Keyboard handler
        tile.addEventListener('keydown', function(e) {
            // Enter or Space to select
            if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                var radio = tile.querySelector('input[type="radio"]');
                if (radio) {
                    radio.checked = true;
                    form.submit();
                }
            }

            // Arrow key navigation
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
})();
