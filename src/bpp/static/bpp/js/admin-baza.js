/**
 * Wspólny kod każdej strony panelu /admin/ (admin/base.html).
 *
 * - nagłówek X-CSRFToken dla żądań $.ajax innych niż GET/HEAD/OPTIONS/TRACE
 *   (token z #bpp-admin-csrf[data-csrf] — ciasteczko csrftoken jest HttpOnly),
 * - zamykanie komunikatów: a.close ukrywa komunikat, a z atrybutem
 *   close-href najpierw oznacza go na serwerze jako przeczytany.
 *
 * Dawniej skrypt inline w admin/base.html (ostra CSP, docs/deweloper/csp.md).
 */
(function ($) {
  "use strict";

  function tokenCsrf() {
    var el = document.getElementById("bpp-admin-csrf");
    return el ? el.dataset.csrf : "";
  }

  function csrfSafeMethod(method) {
    // these HTTP methods do not require CSRF protection
    return /^(GET|HEAD|OPTIONS|TRACE)$/.test(method);
  }

  $.ajaxSetup({
    beforeSend: function (xhr, settings) {
      if (!csrfSafeMethod(settings.type) && !this.crossDomain) {
        xhr.setRequestHeader("X-CSRFToken", tokenCsrf());
      }
    },
  });

  $(document).ready(function () {
    $("a.close").click(function (e) {
      e.preventDefault();
      var orig_elem = $(this);

      if (orig_elem.attr("close-href")) {
        $.post(orig_elem.attr("close-href"), "", function () {
          orig_elem.parent().hide();
        });
      } else {
        // Brak close-href, po prostu ukryj element
        orig_elem.parent().hide();
      }
    });
  });
})(django.jQuery);
