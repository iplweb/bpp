/**
 * Przycisk „Dodaj …” z menu importera publikacji na liście wydawnictw
 * (szablon admin/bpp/_przycisk_dodaj_z_importerem.html).
 *
 * Strzałka obok „Dodaj” rozwija i zwija menu z kafelkami importera.
 * Kliknięcie poza menu albo Escape je zamyka.
 */
(function () {
  "use strict";

  function zamknij(strzalka) {
    var menu = document.getElementById(strzalka.getAttribute("aria-controls"));
    if (menu) {
      menu.hidden = true;
    }
    strzalka.setAttribute("aria-expanded", "false");
  }

  function zamknijWszystkie() {
    document
      .querySelectorAll('.bpp-dodaj-split__strzalka[aria-expanded="true"]')
      .forEach(zamknij);
  }

  document.addEventListener("click", function (e) {
    var strzalka = e.target.closest(".bpp-dodaj-split__strzalka");
    if (strzalka) {
      e.preventDefault();
      var otwarte = strzalka.getAttribute("aria-expanded") === "true";
      zamknijWszystkie();
      if (!otwarte) {
        var menu = document.getElementById(
          strzalka.getAttribute("aria-controls")
        );
        if (menu) {
          menu.hidden = false;
          strzalka.setAttribute("aria-expanded", "true");
        }
      }
      return;
    }
    if (!e.target.closest(".bpp-dodaj-menu")) {
      zamknijWszystkie();
    }
  });

  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") {
      return;
    }
    var otwarta = document.querySelector(
      '.bpp-dodaj-split__strzalka[aria-expanded="true"]'
    );
    if (otwarta) {
      zamknij(otwarta);
      otwarta.focus();
    }
  });
})();
