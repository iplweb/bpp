/*
 * Menu górne: pierwszy pomiar, czy pasek mieści się w jednym wierszu —
 * zaraz po jego znacznikach (top_bar.html), zanim przeglądarka go narysuje.
 * Bez tego przy pierwszej wizycie (albo nowej szerokości okna) przez ułamek
 * sekundy widać pasek w dwóch wierszach, zanim po inicjalizacji Foundation
 * zwinie go top-bar-zwijanie.js.
 *
 * Osobny plik zamiast skryptu inline — ostra polityka CSP
 * (docs/administrator/zaawansowane.md).
 */
if (window.bppMenuZwijanie) {
    window.bppMenuZwijanie.sprawdz();
}
