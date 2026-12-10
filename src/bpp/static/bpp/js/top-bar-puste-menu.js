/*
 * Pasek górny (top_bar.html): chowa puste menu „raporty” i „ewaluacja”.
 * Ładowany synchronicznie zaraz za tymi menu — działa, zanim Foundation
 * zainicjalizuje pasek.
 */
(function () {
    var raportMenu = document.getElementById("top-bar-menu-raportow");
    if (raportMenu) {
        // Usuń <hr> z początku i końca listy.
        while (raportMenu.firstElementChild
               && raportMenu.firstElementChild.tagName === "HR") {
            raportMenu.firstElementChild.remove();
        }
        while (raportMenu.lastElementChild
               && raportMenu.lastElementChild.tagName === "HR") {
            raportMenu.lastElementChild.remove();
        }
        // Puste menu raportów — schowaj całą pozycję paska.
        if (raportMenu.children.length === 0) {
            raportMenu.parentElement.style.display = "none";
        }
    }

    // Menu ewaluacji: schowaj, gdy obie kolumny są puste.
    var ewaluacjaMenu = document.getElementById("top-bar-menu-ewaluacji");
    if (ewaluacjaMenu) {
        var kolumny = ewaluacjaMenu.querySelectorAll("ul.menu.vertical");
        var wszystkiePuste = true;
        kolumny.forEach(function (kolumna) {
            if (kolumna.querySelectorAll("li").length > 0) {
                wszystkiePuste = false;
            }
        });
        if (kolumny.length === 0 || wszystkiePuste) {
            ewaluacjaMenu.parentElement.style.display = "none";
        }
    }
})();
