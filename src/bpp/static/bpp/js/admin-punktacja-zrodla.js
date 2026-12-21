/**
 * Przyciski „Uzupełnij punktację” i „Dodaj punktację do źródła” w formularzu
 * wydawnictwa ciągłego. Nazwy pól punktacji z json_script #bpp-pola-punktacji.
 *
 * Dawniej skrypt inline w admin/bpp/wydawnictwo_ciagle/change_form.html (ostra CSP,
 * docs/deweloper/csp.md).
 */
(function ($) {
    $(document).ready(function () {
        var wypelnij_pola_punktacji, dodaj_punktacje_do_zrodla, names;

        wypelnij_pola_punktacji = "Wypełnij pola punktacji";
        dodaj_punktacje_do_zrodla = "Dodaj punktację do źródła";
        names = JSON.parse(document.getElementById("bpp-pola-punktacji").textContent);

        /*
         W razie zmiany źródła LUB roku, ustaw domyślne wartości tekstu
         na przyciskach punktacji.
         */

        function resetButtonText() {
            $("#id_wypelnij_pola_punktacji_button").val(wypelnij_pola_punktacji);
            $("#id_dodaj_punktacje_do_zrodla_button").val(dodaj_punktacje_do_zrodla);
        }

        names.forEach(function (n) {
            $("#id_" + n).change(resetButtonText);
        });

        // Źródło i rok leżą w innej zakładce formularza niż przyciski
        // punktacji — po komunikacie przełącz na pole (admin-pokaz-pole.js).
        function pokazPole(selektor) {
            if (window.bpp && window.bpp.pokazPole) {
                window.bpp.pokazPole(selektor);
            }
        }

        function walidujParametry() {
            var zrodlo, rok;

            zrodlo = $("#id_zrodlo").val();
            if (zrodlo == "") {
                alert("Najpierw wybierz jakieś źródło.");
                pokazPole("#id_zrodlo");
                return false;
            }

            rok = $("#id_rok").val();
            if (rok == '') {
                alert("Uzupełnij pole 'Rok'");
                pokazPole("#id_rok");
                return false;
            }
            return {rok: rok, zrodlo: zrodlo}
        }

        $("#id_zrodlo").change(resetButtonText);
        $("#id_rok").change(resetButtonText);

        $("#id_uzupelnij_punktacje").css("display", "none");
        $("label[for=id_uzupelnij_punktacje]").css("display", "none");
        $("#id_uzupelnij_punktacje").parent()
            // xss-ok: stały znacznik z kodu, bez danych
            .append('<input type="button" style="width: 200px;" class="grp-button" ' +
                'id="id_wypelnij_pola_punktacji_button" ' +
                'value="Uzupełnij punktację" />')
            // xss-ok: stały znacznik z kodu, bez danych
            .append('<input type="button" style="width: 200px; margin-left: 30px;" ' +
                'class="grp-button" id="id_dodaj_punktacje_do_zrodla_button" ' +
                'value="Dodaj punktację do źródła" />');

        $("#id_dodaj_punktacje_do_zrodla_button").click(function () {
            var ret, data;

            ret = walidujParametry();
            if (ret == false)
                return ret;

            url = "/bpp/api/upload-punktacja-zrodla/" + ret.zrodlo + '/' + ret.rok + '/';
            data = {}
            names.forEach(function (n) {
                data[n] = $("#id_" + n).val();
            });

            // Podwójne kliknięcie: do odpowiedzi drugie nie wychodzi.
            var przycisk = $(this).prop("disabled", true);
            var y = $.ajax({type: "POST", url: url, data: data});
            y.always(function () {
                przycisk.prop("disabled", false);
            });

            y.done(
                function (res) {
                    if (res.result == 'exists') {
                        if (confirm("Punktacja dla tego roku już istnieje. Nadpisać?")) {
                            data.overwrite = "1";
                            console.log(data);
                            var x = $.ajax({
                                type: "POST", url: url,
                                data: data
                            });

                            x.done(
                                function (res) {
                                    if (res.result == 'ok')
                                        $("#id_dodaj_punktacje_do_zrodla_button").val("Punktacja zapisana!");
                                }
                            );

                            x.fail(
                                function (err) {
                                    alert("Wystąpił błąd, status: " + err.status);
                                }
                            );

                        } else
                            return false;
                    }

                    if (res.result == 'ok')
                        $("#id_dodaj_punktacje_do_zrodla_button").val("Dodana!!");
                });

            y.fail(
                function (err) {
                    if (err.status == 404) {
                        if (err.response == "Zrodlo") {
                            alert("Brak danych na temat wybranego źródła");
                            return false;
                        }
                    }

                    alert("Wystąpił błąd, status: " + err.status + ".");
                });


            return false;

        });

        $("#id_wypelnij_pola_punktacji_button").click(function () {
            var ret;

            ret = walidujParametry();
            if (ret == false)
                return ret;

            url = "/bpp/api/punktacja-zrodla/" + ret.zrodlo + '/' + ret.rok + '/';
            var z = $.ajax({
                type: "POST",
                url: url,
            });

            z.done(
                function (data) {
                    names = JSON.parse(document.getElementById("bpp-pola-punktacji").textContent);

                    names.forEach(function (n) {
                        $("#id_" + n).val(data[n]);
                    });

                    $("#id_wypelnij_pola_punktacji_button").val("Wypełniona!");
                });

            z.fail(
                function (err) {
                    if (err.status == 404) {
                        if (err.responseText == "Rok") {
                            alert("Brak danych o punktacji tego " +
                                "źródła dla wpisanego roku.");
                            return false;
                        }
                        if (err.response == "Zrodlo") {
                            alert("Brak danych na temat wybranego źródła");
                            return false;
                        }
                    }

                    alert("Wystąpił błąd, status: " + err.status + ".");
                });

            return false;
        });
    });
}(django.jQuery));
