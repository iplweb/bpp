/**
 * Menu modułu redagowania (#navigation-menu) na ekranie dotykowym.
 *
 * Podmenu otwiera tu `:hover` (admin-menu.css). Na dotyku „najechanie”
 * dorabia przeglądarka po stuknięciu i trzyma je do następnego stuknięcia
 * w coś klikalnego — na iOS stuknięcie w puste miejsce strony menu NIE
 * zamykało. FD#626: stuknięcie pozycji przełącza klasę `over` (admin-menu.css
 * i motywy traktują ją tak samo jak `:hover`), a stuknięcie poza menu ją
 * zdejmuje. Zdarzenia myszy „dorobione” po dotyku są blokowane
 * (preventDefault na touchend), więc `:hover` się nie przykleja. Pozycje
 * z podmenu mają href="#", więc nie odbiera to żadnego linku.
 *
 * Mysz działa bez zmian — ten skrypt przełącza podmenu wyłącznie dotykiem.
 * Pilnuje tego test src/integration_tests/test_admin_menu_dotyk.py.
 */
(function () {
  "use strict";

  // Przesunięcie palca o więcej niż tyle pikseli to przewijanie, nie stuknięcie.
  var PROG_PRZESUNIECIA = 10;

  function init() {
    var menu = document.getElementById("navigation-menu");
    if (!menu) {
      return;
    }
    var pozycje = Array.prototype.filter.call(menu.children, function (li) {
      return !!li.querySelector(":scope > ul");
    });

    function zamknij(procz) {
      pozycje.forEach(function (li) {
        if (li !== procz) {
          li.classList.remove("over");
        }
      });
    }

    pozycje.forEach(function (li) {
      var link = li.querySelector(":scope > a");
      if (!link) {
        return;
      }
      // Stuknięcie = touchend bez przesunięcia palca. Na telefonie pasek
      // ikon przewija się palcem w bok (admin-menu.css) — touchstart nie może
      // być blokowany, inaczej przesunięcie zaczęte na ikonie nie przewija.
      // preventDefault na touchend blokuje dorobione zdarzenia myszy (i klik),
      // więc `:hover` dalej się nie przykleja.
      var start = null;
      link.addEventListener(
        "touchstart",
        function (e) {
          var t = e.touches[0];
          start = { x: t.clientX, y: t.clientY, przesuniety: false };
        },
        { passive: true },
      );
      link.addEventListener(
        "touchmove",
        function (e) {
          if (!start) {
            return;
          }
          var t = e.touches[0];
          if (
            Math.abs(t.clientX - start.x) > PROG_PRZESUNIECIA ||
            Math.abs(t.clientY - start.y) > PROG_PRZESUNIECIA
          ) {
            start.przesuniety = true;
          }
        },
        { passive: true },
      );
      link.addEventListener(
        "touchend",
        function (e) {
          var stukniecie = start && !start.przesuniety;
          start = null;
          if (!stukniecie) {
            return;
          }
          e.preventDefault();
          zamknij(li);
          li.classList.toggle("over");
        },
        { passive: false },
      );
    });

    document.addEventListener(
      "touchstart",
      function (e) {
        if (!menu.contains(e.target)) {
          zamknij(null);
        }
      },
      { capture: true, passive: true },
    );

    // Urządzenia z myszą i ekranem dotykowym: podmenu otwarte dotykiem
    // zamyka też kliknięcie myszą obok.
    document.addEventListener("mousedown", function (e) {
      if (!menu.contains(e.target)) {
        zamknij(null);
      }
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
