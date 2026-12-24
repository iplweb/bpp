/**
 * Anti-FOUC panelu /admin/: admin/base_site.html ukrywa <html> stylem,
 * a ten skrypt (ładowany synchronicznie w <head>) pokazuje stronę.
 *
 * Pokaż stronę po DOMContentLoaded — wtedy DOM, CSS i wszystkie
 * synchroniczne skrypty (w tym handlery jQuery ready inicjujące
 * select2) są gotowe. NIE czekamy na window.load: ono czeka też na
 * obrazki, skrypty async (widget Freshworks z zewnętrznego CDN)
 * i leniwie doładowywane biblioteki (Plotly na dashboardzie), przez
 * co cały admin wisiał biały, dopóki najwolniejszy zasób nie dojechał.
 */
(function () {
  "use strict";

  var shown = false;
  function showPage() {
    if (shown) return;
    shown = true;
    document.documentElement.style.setProperty("visibility", "visible", "important");
    document.documentElement.style.setProperty("opacity", "1", "important");
  }

  document.addEventListener("DOMContentLoaded", function () {
    // Daj select2 chwilę na inicjalizację po jQuery ready
    setTimeout(showPage, 50);
  });
  // Siatka bezpieczeństwa, gdyby DOMContentLoaded już minął
  window.addEventListener("load", showPage);
})();
