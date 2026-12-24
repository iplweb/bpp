/**
 * Zakładki menu django-admin-tools (gdy menu ma pozycję Bookmarks).
 * Dane z data-* elementu <script id="bpp-admin-tools-zakladki">
 * (admin_tools/menu/menu.html); process_bookmarks z admin_tools/js/menu.js.
 */
(function () {
  "use strict";
  var el = document.getElementById("bpp-admin-tools-zakladki");
  var $ = window.jQuery || (window.django && window.django.jQuery);
  if (!el || !$ || typeof window.process_bookmarks !== "function") {
    return;
  }
  $(function () {
    window.process_bookmarks(el.dataset.url, el.dataset.title, el.dataset.prompt);
  });
})();
