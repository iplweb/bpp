/**
 * Dane wysłane do PBN (SentData): przycisk „Wyślij ponownie” w formularzu.
 *
 * Dawniej skrypt inline w admin/pbn_api/sentdata/change_form.html (ostra CSP, docs/deweloper/csp.md).
 */
(function ($) {

    $(document).ready(function () {

        btn = $("a.grp-delete-link");
        wyslij_ponownie = $("<input/>")
            .attr("id", "wyslij-ponownie")
            .attr("class", "grp-button")
            .attr("type", "button")
            .attr("value", "Wyślij ponownie");

        btn.parent().parent().append($("<li/>").append(wyslij_ponownie));

        $("#wyslij-ponownie").click(function () {
            pub_id = location.href.split("/")[6];
            $("#_selected_action").val(pub_id)
            $("#wyslij_ponownie").submit()
        });

    });

})(django.jQuery);
