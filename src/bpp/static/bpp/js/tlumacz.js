// Tłumaczenie tekstów skryptów BPP (FD 669).
//
// Teksty w skryptach mają polskie msgid: ``_("Skopiowano")``. Po polsku
// funkcja zwraca tekst bez zmian, po angielsku bierze tłumaczenie z katalogu
// ``django.catalog`` (jsi18n-en.js, generowany z ``djangojs.po``). Gdy katalogu
// nie ma (np. testy JS), zwraca tekst źródłowy.
//
// Nazwa ``_`` jest celowa: to domyślne słowo kluczowe xgettext dla JS, więc
// ``manage.py makemessages -d djangojs`` wyciąga te teksty bez konfiguracji.

export function _(tekst) {
    const gettext = typeof window !== "undefined" ? window.gettext : undefined;
    return typeof gettext === "function" ? gettext(tekst) : tekst;
}

// Wstawia wartości w miejsca ``%(nazwa)s`` (jak ``interpolate`` Django).
export function wstaw(tekst, wartosci) {
    return tekst.replace(/%\((\w+)\)s/g, (cale, klucz) =>
        klucz in wartosci ? String(wartosci[klucz]) : cale,
    );
}
