/*
 * DataTables: polski język + lengthMenu ustawiamy SYNCHRONICZNIE, zaraz po
 * bundlu (który definiuje $.fn.dataTable), a NIE w $(document).ready na dole
 * <body>. Inicjalizacje DataTables w blokach content rejestrują swój
 * $(document).ready WCZEŚNIEJ i odpalały się przed ready-em z bare.html →
 * tabela startowała z angielskim „Search". Ustawienie domyślnych
 * synchronicznie gwarantuje, że każdy późniejszy .DataTable() je widzi.
 *
 * Adres pliku z tłumaczeniem: atrybut data-jezyk-url tego <script>.
 */
(function () {
    var skrypt = document.currentScript;
    var url = skrypt && skrypt.getAttribute("data-jezyk-url");
    if (window.jQuery && jQuery.fn.dataTable && jQuery.fn.dataTable.defaults) {
        jQuery.extend(true, jQuery.fn.dataTable.defaults, {
            language: url ? { url: url } : {},
            lengthMenu: [
                [10, 25, 50, 100, -1],
                [10, 25, 50, 100, "wszystkie"],
            ],
        });
    }
})();
