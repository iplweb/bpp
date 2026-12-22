/**
 * Liczba N (index.html): blokada przycisku „Oblicz liczbę N” po wysłaniu
 * formularza. Dawniej skrypt inline.
 */
    $(document).ready(function() {
        $('#obliczLiczbeNForm').on('submit', function(e) {
            var $button = $('#obliczLiczbeNButton');
            var $icon = $button.find('i');

            // Sprawdź czy przycisk jest już zablokowany
            if ($button.prop('disabled')) {
                e.preventDefault();
                return false;
            }

            // Zablokuj przycisk
            $button.prop('disabled', true);

            // Dodaj klasę disabled (wizualne wyszarzenie)
            $button.addClass('disabled');

            // Zmień ikonę i tekst na wskaźnik ładowania
            $icon.removeClass('fi-refresh');
            $icon.addClass('fi-clock');
            $button.html('<i class="fi-clock"></i> Obliczanie liczby N...');
        });
    });
