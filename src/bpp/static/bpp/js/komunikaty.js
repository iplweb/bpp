/*
 * Komunikaty (django.contrib.messages) i gniazdo powiadomień
 * channels_broadcast (base.html).
 *
 * Dane z bloków JSON (json_script), nie ze skryptu inline:
 * - #bpp-komunikaty — lista komunikatów z serwera
 *   (filtr komunikaty_do_json w bpp/templatetags/komunikaty.py),
 * - #extra-channels — dodatkowe kanały dla zalogowanych,
 * - #bpp-komunikaty-csrf[data-csrf] — token CSRF (tylko zalogowani),
 * - #bpp-komunikaty-start[data-init-kanalow] — pusty, gdy strona sama
 *   inicjalizuje gniazdo (blok channels_broadcast_init w base.html).
 */
$(document).ready(function () {
    function zJson(id) {
        var el = document.getElementById(id);
        return el ? JSON.parse(el.textContent) : null;
    }

    var start = document.getElementById("bpp-komunikaty-start");
    var initKanalow = !start || start.getAttribute("data-init-kanalow");
    var kanaly = document.getElementById("extra-channels");

    if (initKanalow) {
        if (kanaly) {
            channelsBroadcast.init(kanaly.textContent);
        } else {
            channelsBroadcast.init();
        }
    }

    if (kanaly) {
        // Zalogowani: zamknięcie komunikatu oznacza go jako przeczytany.
        // POST z tokenem CSRF — serwer (bpp.views.komunikaty) nie przyjmuje
        // GET-a zmieniającego stan.
        var csrf = document.getElementById("bpp-komunikaty-csrf");
        $(document).on("closed.zf", function (event) {
            if ($(event.target).hasClass("ajax-on-close")) {
                var url = $(event.target).data("url");
                if (url) {
                    $.ajax({
                        url: url,
                        type: "POST",
                        headers: {
                            "X-CSRFToken": csrf ? csrf.getAttribute("data-csrf") : ""
                        }
                    });
                }
            }
        });
    }

    (zJson("bpp-komunikaty") || []).forEach(function (komunikat) {
        channelsBroadcast.addMessage(komunikat);
    });
});
