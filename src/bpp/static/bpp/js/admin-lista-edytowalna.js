/**
 * Lista zmian z polami list_editable (admin/change_list.html): lookupy
 * i autocomplete grappelli, kalendarz, porządki w polach URL.
 *
 * Konfiguracja z data-* elementu <script id="bpp-lista-edytowalna">.
 * Odpowiednik grappelli/js/grp_change_list.js z forka, ale z bezpieczniejszą
 * obróbką pól URL (bez ponownego parsowania HTML-a z wartością pola) i bez
 * grappelli.initFilter — BPP ma własny panel filtrów (bpp/js/admin-lista.js).
 * Dawniej skrypt inline (ostra CSP, docs/deweloper/csp.md).
 */
(function ($) {
  "use strict";

  function lista(dane, klucz) {
    return JSON.parse(dane[klucz] || "[]");
  }

  $(document).ready(function () {
    var el = document.getElementById("bpp-lista-edytowalna");
    if (!el) {
      return;
    }
    var dane = el.dataset;
    var prefix = "form";
    var wyniki = $("div.grp-changelist-results");

    grappelli.initDateAndTimePicker();
    $.each(lista(dane, "relatedLookupFk"), function () {
      wyniki
        .find("input[name^='" + prefix + "'][name$='-" + this + "']")
        .grp_related_fk({ lookup_url: dane.relatedLookupUrl });
    });
    $.each(lista(dane, "relatedLookupM2m"), function () {
      wyniki
        .find("input[name^='" + prefix + "'][name$='-" + this + "']")
        .grp_related_m2m({ lookup_url: dane.m2mLookupUrl });
    });
    $.each(lista(dane, "relatedLookupGeneric"), function () {
      var content_type = this[0],
        object_id = this[1];
      wyniki
        .find("input[name^='" + prefix + "'][name$='-" + this[1] + "']")
        .each(function () {
          var nr = $(this).attr("id").split("-")[1];
          $(this).grp_related_generic({
            content_type: "#id_" + prefix + "-" + nr + "-" + content_type,
            object_id: "#id_" + prefix + "-" + nr + "-" + object_id,
            lookup_url: dane.relatedLookupUrl,
          });
        });
    });
    $.each(lista(dane, "autocompleteFk"), function () {
      wyniki
        .find("input[name^='" + prefix + "'][name$='-" + this + "']")
        .each(function () {
          $(this).grp_autocomplete_fk({
            lookup_url: dane.relatedLookupUrl,
            autocomplete_lookup_url: dane.autocompleteLookupUrl,
          });
        });
    });
    $.each(lista(dane, "autocompleteM2m"), function () {
      wyniki
        .find("input[name^='" + prefix + "'][name$='-" + this + "']")
        .each(function () {
          $(this).grp_autocomplete_m2m({
            lookup_url: dane.m2mLookupUrl,
            autocomplete_lookup_url: dane.autocompleteLookupUrl,
          });
        });
    });
    $.each(lista(dane, "autocompleteGeneric"), function () {
      var content_type = this[0],
        object_id = this[1];
      wyniki
        .find("input[name^='" + prefix + "'][name$='-" + this[1] + "']")
        .each(function () {
          var i = $(this).attr("id").match(/-\d+-/);
          if (i) {
            $(this).grp_autocomplete_generic({
              content_type: "#id_" + prefix + i[0] + content_type,
              object_id: "#id_" + prefix + i[0] + object_id,
              lookup_url: dane.relatedLookupUrl,
              autocomplete_lookup_url: dane.autocompleteLookupUrl,
            });
          }
        });
    });
    // reset actions select box
    $(".grp-changelist-actions select").val(-1);
    // find errors and move (because errors should be below form elements)
    $("ul.errorlist").each(function () {
      $(this).parents("td").append($(this));
    });
    // HACK: get rid of currently/change with URL–fields.
    $("p.url").each(function () {
      $(this).find("a").remove();
      // Zostaje samo pole: etykiety „Obecnie:”/„Zmień:” i <br> znikają
      // jako węzły (bez ponownego parsowania HTML-a z wartością pola).
      $(this)
        .contents()
        .filter(function () {
          return this.nodeType === Node.TEXT_NODE || this.nodeName === "BR";
        })
        .remove();
    });
    // HACK: remove input types
    if (dane.cleanInputTypes === "True") {
      grappelli.cleanInputTypes();
    }
  });
})(grp.jQuery);
