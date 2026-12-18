// Zgłoszenie „paczka skryptów strony nie zadziałała”.
//
// SDK Sentry startuje dopiero PO głównej paczce (CACHE/js/output.<hash>.js),
// więc jej nieudanego pobrania nie widzi — do GlitchTipa trafiał sam skutek:
// „$ is not defined”. Przyczynę (404, ucięty plik) zbiera wczesny skrypt inline
// w bare.html do `window.bppNieudaneZasoby`; tu robimy z tego zgłoszenie.

function pomiar(okno, url) {
    const wpisy = okno.performance?.getEntriesByName?.(url) || [];
    const w = wpisy[wpisy.length - 1];
    return w
        ? {
              // Chrome 109+; brak w starszych i w części przeglądarek.
              status_http: w.responseStatus,
              bajtow: w.decodedBodySize,
              czas_ms: Math.round(w.duration),
          }
        : {};
}

function nasz(okno, url) {
    return typeof url === "string" && url.startsWith(okno.location.origin + "/");
}

// null = nie ma czego zgłaszać. Bez `bppNieudaneZasoby` (np. admin, gdzie
// jQuery wczytuje się PO tym skrypcie) brak jQuery o niczym nie świadczy.
export function raportOZasobach(okno) {
    const zebrane = okno.bppNieudaneZasoby;
    if (!Array.isArray(zebrane)) {
        return null;
    }
    const nieudane = zebrane.filter((z) => nasz(okno, z.url));
    const brakJquery = !okno.jQuery;
    if (!nieudane.length && !brakJquery) {
        return null;
    }
    const skrypty = Array.from(okno.document.scripts)
        .map((s) => s.src)
        .filter((src) => nasz(okno, src));
    return {
        message: brakJquery
            ? "Paczka skryptów strony nie zadziałała (brak jQuery)"
            : "Nie wczytano zasobu strony",
        extra: {
            nieudane: nieudane.map((z) => ({ ...z, ...pomiar(okno, z.url) })),
            skrypty: skrypty.map((url) => ({ url, ...pomiar(okno, url) })),
        },
    };
}

// Zdarzenie dla Sentry.captureEvent. NIE captureMessage: SDK v11 ma domyślnie
// attachStacktrace: true, więc captureMessage doklejało syntetyczny wyjątek
// bez typu, z ramkami zminifikowanej paczki. GlitchTip brał wtedy za tytuł
// nazwę funkcji z ostatniej ramki („Ft”, BPP-FRONTEND-38) i grupował po
// ramkach — oba rodzaje raportu ze wszystkich serwerów lądowały w jednym
// błędzie. Samo zdarzenie z `message` ma tytuł równy komunikatowi, a
// `fingerprint` rozdziela rodzaje raportu niezależnie od wersji paczki.
export function zdarzenieRaportu(raport) {
    return {
        message: raport.message,
        level: "error",
        extra: raport.extra,
        fingerprint: ["nieudane-zasoby", raport.message],
    };
}
