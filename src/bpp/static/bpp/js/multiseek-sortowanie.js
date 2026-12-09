/*
 * Wyszukiwarka (multiseek/index.html): zmiana raportu i sortowania od razu
 * odświeża podgląd; dodatkowe kryteria sortowania schowane, dopóki nieużywane.
 * Ładowany zaraz za paskiem opcji — podpina się do już istniejących elementów.
 */
// Zmiana raportu / sortowania / kierunku od razu odświeża podgląd.
$("#id_report_type, .multiseek-ordering, .multiseek-sort__kierunek-pole")
    .on("change", function () {
        $("#sendQueryButton").click();
    });

// Dodatkowe kryteria sortowania są schowane, dopóki nie są używane.
// Ten ready() rejestruje się po tym z multiseek_fields.html, który
// odtwarza z sesji wybrane sortowanie — więc widzimy już wartości.
function multiseekPokazSortowania() {
    $(".multiseek-sort").each(function () {
        var uzywane = $(this).find("select").prop("selectedIndex") > 0;
        if (uzywane) {
            $(this).prop("hidden", false);
        }
    });
    $("#multiseekDodajSortowanie").prop(
        "hidden", $(".multiseek-sort[hidden]").length === 0
    );
}

$(document).ready(multiseekPokazSortowania);

$(".multiseek-sort [data-action=usun-sortowanie]").on("click", function () {
    var sort = $(this).closest(".multiseek-sort");
    sort.find("select").prop("selectedIndex", 0);
    sort.find(".multiseek-sort__kierunek-pole").prop("checked", false);
    sort.prop("hidden", true);
    $("#multiseekDodajSortowanie").prop("hidden", false);
    $("#sendQueryButton").click();
});

$("#multiseekDodajSortowanie").on("click", function () {
    var nastepne = $(".multiseek-sort[hidden]").first();
    nastepne.prop("hidden", false);
    nastepne.find("select").trigger("focus");
    $(this).prop("hidden", $(".multiseek-sort[hidden]").length === 0);
});
