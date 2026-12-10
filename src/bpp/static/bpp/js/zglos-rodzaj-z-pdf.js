/*
 * Kreator zgłoszenia publikacji — krok „rodzaj” z PDF
 * (zglos_publikacje/step_rodzaj_z_pdf.html): kafelki tylko zaznaczają wybór.
 */
(function() {
    // Kafelki tylko zaznaczają wybór (bez wysyłania formularza);
    // zaznaczony kafelek dostaje klasę `selected`.
    document.querySelectorAll('.tile-grid').forEach(function(siatka) {
        var kafelki = siatka.querySelectorAll('.tile-card');
        function odswiez() {
            kafelki.forEach(function(k) {
                var radio = k.querySelector('input[type="radio"]');
                k.classList.toggle('selected', !!(radio && radio.checked));
            });
        }
        kafelki.forEach(function(kafel) {
            var radio = kafel.querySelector('input[type="radio"]');
            if (!radio) return;
            radio.addEventListener('change', odswiez);
            kafel.addEventListener('keydown', function(e) {
                if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    radio.checked = true;
                    odswiez();
                }
            });
        });
        odswiez();
    });
})();
