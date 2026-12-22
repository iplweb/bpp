// FD#746: po zapisie uczelni w module redagowania (ciasteczko ustawia
// UczelniaAdmin.response_change/response_add) daj znać konfiguratorowi
// wyglądu otwartemu w innej karcie, żeby odświeżył logo, grafikę w tle
// i ikonę. Konfigurator i tak sprawdza je po powrocie na swoją kartę.
(function () {
    var NAZWA = "bpp_dane_uczelni_zapisane";
    if (document.cookie.split("; ").every(function (c) {
        return c.indexOf(NAZWA + "=") !== 0;
    })) {
        return;
    }
    document.cookie = NAZWA + "=; Max-Age=0; Path=/; SameSite=Lax";
    if (typeof BroadcastChannel === "undefined") return;
    var kanal = new BroadcastChannel("bpp-dane-uczelni");
    kanal.postMessage({ zapisano: Date.now() });
    kanal.close();
})();
