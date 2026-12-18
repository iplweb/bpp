// Drobne helpery DOM budowane bez innerHTML — etykiety pochodzą z nazwisk
// autorów (dane z bazy), więc nie wstrzykujemy ich jako HTML (XSS-safe).

// Tłumaczenia (FD 669): katalog daje bundle BPP (jsi18n-pl.js +
// jsi18n-en.js, window.gettext). Bez niego — polski tekst źródłowy.
export function t(tekst) {
    return window.gettext ? window.gettext(tekst) : tekst;
}

// Liczba mnoga z podstawieniem %(n)s.
export function tn(pojedyncza, mnoga, n) {
    const fmt = window.ngettext
        ? window.ngettext(pojedyncza, mnoga, n)
        : (n === 1 ? pojedyncza : mnoga);
    return fmt.replace("%(n)s", String(n));
}

// Usuwa wszystkie dzieci elementu.
export function wyczysc(el) {
    while (el.firstChild) {
        el.removeChild(el.firstChild);
    }
}

// Tworzy link akcji (blokowy). `zewnetrzny` -> nowa karta + rel=noopener.
export function linkAkcja(href, text, zewnetrzny) {
    const a = document.createElement("a");
    a.href = href;
    a.textContent = text;
    a.style.display = "block";
    a.style.marginTop = "4px";
    if (zewnetrzny) {
        a.target = "_blank";
        a.rel = "noopener";
    }
    return a;
}

// Wymusza pobranie pliku spod `href` pod nazwą `nazwa`.
export function pobierzPlik(href, nazwa) {
    const a = document.createElement("a");
    a.href = href;
    a.download = nazwa;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
}
