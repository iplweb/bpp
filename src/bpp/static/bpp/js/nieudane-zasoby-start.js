/*
 * Nieudane pobranie skryptów strony (bare.html, przy SENTRY_CLIENT): SDK
 * błędów wczytuje się dopiero po nich, więc samo by tego nie zobaczyło.
 * Ten plik (synchronicznie w <head>, PRZED bundlem) zbiera zdarzenia do
 * window.bppNieudaneZasoby, a zgłasza je nieudane-zasoby.js.
 */
window.bppNieudaneZasoby = [];
window.addEventListener("error", function (e) {
    var cel = e.target;
    if (cel && cel.tagName === "SCRIPT" && cel.src) {
        window.bppNieudaneZasoby.push({ url: cel.src, opis: "nie pobrano" });
    } else if (e.filename && !window.jQuery) {
        window.bppNieudaneZasoby.push({ url: e.filename, opis: String(e.message) });
    }
}, true);
