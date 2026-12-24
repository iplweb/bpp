/*
 * Inicjalizacja Foundation i wtyczek — ładowana NA KOŃCU <body> (bare.html),
 * żeby jej $(document).ready odpalał się po ready-ach z treści strony
 * (tak jak dawny skrypt inline w tym miejscu).
 */
$(document).ready(function () {
    $(document).foundation();

    // Domyślny motyw Select2 (polski język ustawia już bundle).
    if ($.fn.select2 && $.fn.select2.defaults) {
        $.fn.select2.defaults.set("theme", "foundation");
    }

    // DataTables defaults (polski język + lengthMenu) ustawia synchronicznie
    // datatables-domyslne.js w <head>, zaraz po bundlu — patrz komentarz tam.

    // Foundation gotowe — pokaż menu ukryte do inicjalizacji (start-strony.js).
    document.documentElement.classList.remove("bpp-js-init");
});

// Po otwarciu Select2 kursor w polu wyszukiwania.
$(document).on("select2:open", function () {
    setTimeout(function () {
        var pole = document.querySelector(".select2-search__field");
        if (pole) pole.focus();
    }, 10);
});
