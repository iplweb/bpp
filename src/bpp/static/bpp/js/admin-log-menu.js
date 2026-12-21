/**
 * Statystyka kliknięć w menu panelu /admin/ (pulpit: najczęściej używane).
 *
 * Adres z #menu-container[data-log-url] (admin/base_site.html), token CSRF
 * z #bpp-admin-csrf[data-csrf] (admin/base.html). Dawniej skrypt inline.
 */
(function ($) {
  "use strict";

  $(document).ready(function () {
    var menu = document.getElementById("menu-container");
    if (!menu || !menu.dataset.logUrl) {
      return;
    }
    var csrf = document.getElementById("bpp-admin-csrf");

    // Przechwytywanie kliknięć w menu admin - WSZYSTKIE linki w menu-container
    $("#menu-container a").on("click", function () {
      var $link = $(this);
      var menuLabel = $link.text().trim();
      var menuUrl = $link.attr("href");

      // Nie loguj kliknięć w # (placeholder links)
      if (!menuUrl || menuUrl === "#" || menuUrl === "javascript://") {
        return;
      }

      // Wyślij dane do backendu (asynchronicznie, nie blokuj nawigacji);
      // błąd zapisu statystyki nie może przerywać nawigacji.
      $.ajax({
        url: menu.dataset.logUrl,
        type: "POST",
        data: {
          menu_label: menuLabel,
          menu_url: menuUrl,
          csrfmiddlewaretoken: csrf ? csrf.dataset.csrf : "",
        },
        async: true,
      });
    });
  });
})(grp.jQuery);
