// Uzupełnienie actions.js Grappelli dla list z przeciąganiem (adminsortable2).
//
// Po przeciągnięciu wiersza SortableJS wysyła na <tbody> zdarzenie „change”,
// które actions.js bierze za niezapisaną edycję i przy uruchamianiu akcji
// ostrzega o utracie zmian. adminsortable2 poprawia to we własnej kopii
// actions.js, ale ta nie działa z szablonami Grappelli (patrz
// bpp/admin/helpers/sortable.py) — zatrzymujemy więc samo zdarzenie.
document.addEventListener(
    "change",
    (e) => {
        if (e.target.classList?.contains("ignore-list-changes")) {
            e.stopPropagation();
        }
    },
    true,
);
