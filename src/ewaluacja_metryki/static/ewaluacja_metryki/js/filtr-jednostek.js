/**
 * Metryki jednostek: filtrowanie listy na żywo bez przeładowania strony.
 * Bez JS działa zwykły formularz ?q=. Normalizacja jak w do_wyszukiwania()
 * w widoku: małe litery, bez polskich znaków. Liczba wszystkich jednostek:
 * data-wszystkich pola wyszukiwania. Dawniej skrypt inline.
 */
(function () {
    var pole = document.getElementById("metryki-jednostek-q");
    var wiersze = document.querySelectorAll("#metryki-jednostek-tabela tbody tr");
    var brak = document.getElementById("metryki-jednostek-brak");
    var licznik = document.getElementById("metryki-jednostek-licznik");
    if (!pole) { return; }
    var wszystkich = parseInt(pole.dataset.wszystkich, 10);
    function normalizuj(t) {
        return t.replace(/ł/g, "l").replace(/Ł/g, "l").toLowerCase()
            .normalize("NFD").replace(/[\u0300-\u036f]/g, "");
    }
    function filtruj() {
        var slowa = normalizuj(pole.value).split(/\s+/).filter(Boolean);
        var widoczne = 0;
        wiersze.forEach(function (w) {
            var tekst = w.getAttribute("data-szukaj");
            var pasuje = slowa.every(function (s) { return tekst.indexOf(s) !== -1; });
            w.hidden = !pasuje;
            if (pasuje) { widoczne++; }
        });
        brak.hidden = widoczne > 0;
        licznik.textContent = slowa.length
            ? "Znaleziono " + widoczne + " z " + wszystkich + " jednostek."
            : wszystkich + " jednostek z metrykami.";
    }
    pole.addEventListener("input", filtruj);
})();
