/**
 * Przycisk „Pobierz PubmedID” przy polu „PubMed ID”.
 *
 * Formularze w panelu /admin/; dołączane przez admin/pubmed_id_button_handler.html (dane z data-* elementu <script>).
 * Dawniej skrypt inline (ostra CSP, docs/deweloper/csp.md).
 */
(function ($) {
    var dane = document.currentScript.dataset;
    $(document).ready(function () {
        var i = $("#id_pubmed_id");

        $("<input id='id_pubmed_id_get' type='button' value='Pobierz PubmedID'/>").insertAfter(i);

        var pubmed_button = $("#id_pubmed_id_get");
        var orig = pubmed_button.val();

        pubmed_button.click(function () {
            var t = $("#id_tytul_oryginalny").val();
            if (!t) {
                alert("Aby wykonać zapytanie, potrzebny jest tytuł w polu 'Tytuł oryginalny'.");
                // Tytuł jest w zakładce „Opis”, przycisk — w „Identyfikatory i linki”.
                if (window.bpp && window.bpp.pokazPole) {
                    window.bpp.pokazPole("#id_tytul_oryginalny");
                }
                return;
            }

            pubmed_button.val("Czekaj...");
            pubmed_button.attr('disabled', true);

            $.ajax({
                type: "POST",
                url: dane.url,
                data: {t: t},
                error: function (request, status, error) {
                    alert('Wystąpił błąd (' + status + ', ' + error + '). Najpewniej może być on związany z ' +
                        'problemem połączenia z bazą PubMed. Spróbuj za chwilę jeszcze raz.');

                    pubmed_button.val("Spróbuj jeszcze raz!");
                    pubmed_button.attr('disabled', false);

                    return;
                },
                success: function (data, text) {
                    var found = false;

                    pubmed_button.attr('disabled', false);

                    if (data.error) {
                        var zt = "Zmień tytuł i spróbuj jeszcze raz.";
                        alert("Błąd z serwera: " + data.error + "\r\n\r\nWyszukiwanie odbywa się " +
                            "po wartości z pola 'Tytuł oryginalny'. " + zt);
                        pubmed_button.val(zt);
                        return;
                    }

                    pubmed_button.val("Pobrano!");

                    ["pubmed_id", "doi", "pmc_id"].forEach(
                        function (element, index, array) {
                            if (data[element]) {

                                $("#id_" + element).val(data[element]);
                                found = true;
                            }
                        }
                    );

                    if (!found)
                        pubmed_button.val("Brak danych w PubMed!");
                    else {
                        var at = 'Dane wypełnione na podstawie rekordu z PubMed: ' + data['title'];
                        if (data.doi)
                            at += "\r\n\r\nhttp://dx.doi.org/" + data['doi'];
                        alert(at);
                    }
                }
            });

        });


    });
}(django.jQuery));
