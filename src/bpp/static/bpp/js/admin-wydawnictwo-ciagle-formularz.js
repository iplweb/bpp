/**
 * Formularz wydawnictwa ciągłego: przyciski „Tamże” i „Toż”, otwarte puste
 * formularze nagrody i zewnętrznej bazy danych, poprawka gramatyki „Dodaj kolejną nagrodę”.
 *
 * Dawniej skrypt inline w admin/bpp/wydawnictwo_ciagle/change_form.html (ostra CSP,
 * docs/deweloper/csp.md).
 */
(function ($) {
    pub_id = $("#id_autorzy_set-__prefix__-rekord").val()

    // Otwórz niewidoczny stacked inline z nagrodą - tak, aby
    // po kliknięciu "dodaj nagrodę" dodał się otwarty formularz, a nie
    // linia z napisem "nagroda"
    $("#bpp-nagroda-content_type-object_id-empty")
        .removeClass("grp-closed")
        .addClass("grp-open");

    $("#wydawnictwo_ciagle_zewnetrzna_baza_danych_set-empty")
        .removeClass("grp-closed")
        .addClass("grp-open");

    // Gramatyka
    // Tylko węzły tekstowe — bez ponownego parsowania HTML-a linków.
    $('a').contents().each(function () {
        if (this.nodeType === Node.TEXT_NODE) {
            this.nodeValue = this.nodeValue.replace(
                'Dodaj kolejne nagroda', 'Dodaj kolejną nagrodę');
        }
    });


    if (pub_id) {
        btn = $("input[name=_continue]");
        tamze = $("<input/>")
            .attr("id", "tamze")
            .attr("class", "grp-button")
            .attr("type", "button")
            .attr("value", "Tamże");

        toz = tamze.clone()
            .attr("id", "toz")
            .attr("value", "Toż");

        btn.parent().parent().append($("<li/>").append(tamze));
        btn.parent().parent().append($("<li/>").append(toz));

        $("#tamze").click(function () {
            data = {
                "zrodlo": $("select[name=zrodlo]").val(),
                "informacje": $("textarea[name=informacje]").val(),
                // "szczegoly": $("input[name=szczegoly]").val(),
                "uwagi": $("textarea[name=uwagi]").val(),
                // "www": $("input[name=www]").val(),
                "rok": $("input[name=rok]").val(),

                "charakter_formalny": $("select[name=charakter_formalny]").val(),
                "jezyk": $("select[name=jezyk]").val(),
                "typ_kbn": $("select[name=typ_kbn]").val(),

                "punkty_kbn": $("input[name=punkty_kbn]").val(),
                "impact_factor": $("input[name=impact_factor]").val(),
                "index_copernicus": $("input[name=index_copernicus]").val(),
                "punktacja_wewnetrzna": $("input[name=punktacja_wewnetrzna]").val(),
                "punktacja_snip": $("input[name=punktacja_snip]").val(),
                "kwartyl_w_wos": $("select[name=kwartyl_w_wos]").val(),
                "kwartyl_w_scopus": $("select[name=kwartyl_w_scopus]").val(),

                "kc_punkty_kbn": $("input[name=kc_punkty_kbn]").val(),
                "kc_impact_factor": $("input[name=kc_impact_factor]").val(),
                "kc_index_copernicus": $("input[name=kc_index_copernicus]").val()
            }
            window.onbeforeunload = function (e) {
            };
            location.href = "../../add/?" + $.param(data);
        });

        $("#toz").click(function () {
            if (confirm('Utworzysz kopię tego rekordu. Czy kontynuować?')) {
                window.onbeforeunload = function (e) {
                };
                // Klonowanie to mutacja — POST + token CSRF (dawniej
                // GET-nawigacja). Formularz budujemy natywnym DOM (nie
                // jQuery-z-HTML-stringa), a submit nawiguje jak
                // location.href; serwer zwraca redirect na świeżą kopię.
                // Ten sam UX, zero dodatkowych kliknięć.
                // Ukośnik na końcu wymagany: wzorzec to toz/<pk>/, a
                // APPEND_SLASH nie przekieruje POST-a (zgubiłby ciało).
                var tozForm = document.createElement("form");
                tozForm.method = "post";
                // pub_id to PK (liczba). parseInt sanitizuje wartość
                // czytaną z DOM (.val()), żeby nie przenosiła meta-znaków
                // do URL-a — usuwa CodeQL js/xss-through-dom u źródła.
                tozForm.action = "../../toz/" + parseInt(pub_id, 10) + "/";
                var tozCsrf = document.createElement("input");
                tozCsrf.type = "hidden";
                tozCsrf.name = "csrfmiddlewaretoken";
                tozCsrf.value = document.querySelector(
                    "input[name=csrfmiddlewaretoken]").value;
                tozForm.appendChild(tozCsrf);
                document.body.appendChild(tozForm);
                tozForm.submit();
            }
        });
    }
}(django.jQuery));
