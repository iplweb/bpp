/*
 * Start strony — ładowany SYNCHRONICZNIE w <head> (bare.html), przed CSS.
 *
 * Do inicjalizacji Foundation ukrywamy tylko to, co bez JS wygląda źle
 * (reguły html.bpp-js-init w bare.html). Klasę zdejmuje inicjalizacja
 * (inicjalizacja-strony.js); bezpiecznik: gdyby JS padł wcześniej, po 3 s
 * i tak pokaż menu.
 *
 * Osobny plik zamiast skryptu inline — patrz ostra polityka CSP
 * (docs/administrator/zaawansowane.md).
 */
document.documentElement.classList.add("bpp-js-init");
setTimeout(function () {
    document.documentElement.classList.remove("bpp-js-init");
}, 3000);
