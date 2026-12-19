// Formularz nowego importu pracowników: potwierdzenie przy zaznaczaniu
// groźnych opcji z szuflady. Przeniesione ze skryptu inline szablonu
// importpracownikow_form.html (CSP bez 'unsafe-inline').
document.addEventListener('DOMContentLoaded', function () {
    var cb = document.getElementById('id_przepnij_wszystkie_prace');
    if (!cb) { return; }
    cb.addEventListener('change', function () {
        if (!cb.checked) { return; }
        var ok = confirm(
            "UWAGA — PRZEPIĘCIE WSZYSTKICH PRAC\n\n" +
            "Zaznaczasz opcję, która DOMYŚLNIE oznaczy WSZYSTKIE prace " +
            "autorów do przepięcia na jednostki z pliku.\n\n" +
            "Na DOJRZAŁEJ bazie produkcyjnej przepnie to HISTORYCZNE " +
            "afiliacje — to zwykle NIE jest to, czego chcesz. Zaznaczaj " +
            "tylko przy imporcie do ŚWIEŻEJ bazy.\n\n" +
            "Czy na pewno wiesz, co robisz?"
        );
        if (!ok) { cb.checked = false; }
    });
    var cbDaty = document.getElementById('id_nadpisuj_daty_zatrudnienia');
    if (cbDaty) {
        cbDaty.addEventListener('change', function () {
            if (!cbDaty.checked) { return; }
            var ok = confirm(
                "UWAGA — NADPISYWANIE DAT ZATRUDNIENIA\n\n" +
                "Zaznaczasz opcję, która przy zapisie osób NADPISZE " +
                "istniejące daty rozpoczęcia/zakończenia pracy " +
                "wartościami z pliku (dla osób obecnych w pliku).\n\n" +
                "Ręcznie ustawione daty w bazie zostaną UTRACONE tam, " +
                "gdzie plik niesie inną datę.\n\n" +
                "Użyj tylko, gdy plik jest źródłem prawdy o datach " +
                "(np. korekta po imporcie bez dat).\n\n" +
                "Czy na pewno wiesz, co robisz?"
            );
            if (!ok) { cbDaty.checked = false; }
        });
    }
});
