/**
 * Formularz zmiany w panelu /admin/: otwiera każdą zwiniętą sekcję
 * (.grp-collapse), w której jest wypełnione pole. Klasa
 * grp-never-open-automatically wyłącza to dla sekcji.
 *
 * Dawniej skrypt inline w admin/change_form.html (ostra CSP).
 */
(function ($) {
  "use strict";

  $(document).ready(function () {
    $("#grp-content-container .grp-collapse").each(function () {
      var has_value = false;

      $(this).find("input[type=checkbox]").each(function () {
        if ($(this).prop("checked")) has_value = true;
      });

      $(this).find("input[type!=checkbox]").each(function () {
        if ($(this).val() && $(this).val() != 0) has_value = true;
      });

      $(this).find("textarea").each(function () {
        if ($(this).val()) has_value = true;
      });

      $(this).find("select").each(function () {
        var v = $(this).val();
        if (v != "" && v != "unknown") has_value = true;
      });

      if ($(this).hasClass("grp-never-open-automatically")) {
        has_value = false;
      }

      if (has_value) {
        $(this).addClass("grp-open").removeClass("grp-closed");
      }
    });
  });
})(grp.jQuery);
