// Filtr zgłoszeń błędów z przeglądarki — wspólny dla Rollbara (`checkIgnore`,
// patrz rollbar.html) i Sentry/GlitchTip (`beforeSend`, patrz
// bledy-przegladarki-entry.js). Reguła jest jedna, różni się tylko odczyt
// ramek i opisu wyjątku z payloadu danego backendu.
//
// Odsiewamy dwie klasy zgłoszeń, z którymi NIC nie da się zrobić:
//
// 1. Błędy pochodzące wyłącznie z obcych skryptów — rozszerzenia przeglądarki,
//    skrypty wstrzykiwane przez serwery pośredniczące, dawniej widget UserWay.
//    Przykład: SyntaxError "invalid group specifier name" (lookbehind
//    w regexie, nieobsługiwany przez Safari < 16.4) w cudzym bundlu. To nie
//    nasz kod — nie mamy jak tego naprawić ani nawet zdiagnozować.
//
// 2. Zgłoszenia, które nie mają ANI lokalizacji, ANI treści — czyli klasa
//    "(unknown)" z komunikatem "{}". Powstają, gdy window.onerror dostaje
//    zdarzenie zamiast Errora (nieudane ładowanie <link>).
//
//    UWAGA: sam brak lokalizacji NIE wystarcza do wyciszenia. Wcześniejsza,
//    szersza wersja tej reguły zjadała nasze własne błędy: ręczne
//    `Rollbar.error("...")` (buduje `body.message`, zero ramek), odrzucone
//    obietnice z reason innym niż Error (ramka "(unknown)") oraz SyntaxError
//    z Rollbar #502 — a ten ostatni jest najpewniej sygnałem, że któryś nasz
//    statyk nie parsuje się na starszej przeglądarce.
//
// ZASADA: w razie wątpliwości RAPORTUJ. Filtr, który przez własny błąd
// wycisza prawdziwe awarie, jest gorszy niż brak filtra — dlatego każda
// nierozpoznana sytuacja (brak payloadu, nieznany kształt) daje `false`.
//
// Ten plik jest ZWYKŁYM skryptem, nie modułem: rollbar.html ładuje go wcześnie
// w <head>, a `type="module"` odroczyłby wykonanie i część błędów z czasu
// ładowania strony uciekłaby przed inicjalizacją Rollbara. Do paczki Sentry
// wchodzi importem dla efektu ubocznego.
(function (root) {
    "use strict";

    // Czy `filename` w ogóle wskazuje na jakiś plik? Rollbar wstawia tu
    // czasem "(unknown)" albo — dla przeglądarek nie podających lokalizacji —
    // sam komunikat błędu ("SyntaxError: Unexpected token =").
    function czyUzytecznaSciezka(filename) {
        if (!filename || typeof filename !== "string") {
            return false;
        }
        return /^https?:\/\//.test(filename) || filename.charAt(0) === "/";
    }

    function czyNaszaSciezka(filename, origin) {
        if (filename.charAt(0) === "/") {
            // Ścieżka względna → zawsze z bieżącego origin.
            return true;
        }
        return filename.indexOf(origin + "/") === 0 || filename === origin;
    }

    // Rollbar zapisuje ramki w `body.trace.frames` albo — dla wyjątków
    // łańcuchowych — w `body.trace_chain[].frames`.
    function zbierzRamki(payload) {
        var body = (payload && payload.body) || {};
        var ramki = [];

        if (body.trace && Array.isArray(body.trace.frames)) {
            ramki = ramki.concat(body.trace.frames);
        }
        if (Array.isArray(body.trace_chain)) {
            body.trace_chain.forEach(function (trace) {
                if (trace && Array.isArray(trace.frames)) {
                    ramki = ramki.concat(trace.frames);
                }
            });
        }
        return ramki;
    }

    // Opis wyjątku z `body.trace` albo z pierwszego ogniwa `body.trace_chain`.
    function opisWyjatku(body) {
        if (body.trace && body.trace.exception) {
            return body.trace.exception;
        }
        if (Array.isArray(body.trace_chain) && body.trace_chain.length) {
            return body.trace_chain[0].exception || {};
        }
        return {};
    }

    // Czy zgłoszenie bez lokalizacji niesie JAKĄKOLWIEK treść, na której da
    // się pracować. Rollbar #444 to `class: "(unknown)"`, `message: "{}"` —
    // powstaje, gdy window.onerror dostaje zdarzenie zamiast Errora (nieudane
    // ładowanie <link>). Tam faktycznie nie ma czego szukać.
    function czyPustyOpis(wyjatek) {
        var klasa = wyjatek.class;
        var komunikat = wyjatek.message;
        var bezKlasy = !klasa || klasa === "(unknown)";
        var bezKomunikatu = !komunikat || komunikat === "{}";
        return bezKlasy && bezKomunikatu;
    }

    function czyPominac(payload, origin) {
        if (!payload || !payload.body || !origin) {
            return false;
        }

        var body = payload.body;

        // Brak `trace`/`trace_chain` → to nie jest raport o wyjątku, tylko
        // ręczny log (`Rollbar.error("...")` buduje `body.message`) albo
        // komunikat samego Rollbara o przekroczeniu rate-limitu. Nigdy nie
        // wyciszamy — to są zgłoszenia, które ktoś wysłał świadomie.
        if (!body.trace && !Array.isArray(body.trace_chain)) {
            return false;
        }

        var sciezki = zbierzRamki(payload).map(function (ramka) {
            return ramka && ramka.filename;
        });
        return czyPominacOpis(
            sciezki,
            czyPustyOpis(opisWyjatku(body)),
            origin,
        );
    }

    // Wspólna reguła obu backendów.
    function czyPominacOpis(wszystkieSciezki, pustyOpis, origin) {
        var sciezki = wszystkieSciezki.filter(czyUzytecznaSciezka);

        if (sciezki.length) {
            var mamyNaszaRamke = sciezki.some(function (sciezka) {
                return czyNaszaSciezka(sciezka, origin);
            });
            // Choć jedna ramka z naszego kodu → to może być nasz błąd.
            return !mamyNaszaRamke;
        }

        // Brak jakiejkolwiek lokalizacji. Wyciszamy TYLKO wtedy, gdy nie ma
        // też treści — inaczej wyrzucilibyśmy m.in. odrzucone obietnice
        // z reason innym niż Error (ramka "(unknown)") oraz SyntaxError
        // z Rollbar #502. Ten ostatni jest szczególnie ważny: przeglądarka
        // ujawnia treść błędu parsowania wyłącznie dla skryptów same-origin
        // (obce bez CORS dostają gołe "Script error."), więc konkretny
        // komunikat sugeruje, że któryś z NASZYCH statyków się nie parsuje —
        // czyli realną regresję kompatybilności, a nie szum.
        return pustyOpis;
    }

    // --- Sentry / GlitchTip -------------------------------------------------

    // Gdy window.onerror nie poda lokalizacji, SDK Sentry dokleja ramkę
    // z adresem BIEŻĄCEJ STRONY i bez numeru linii. To nie jest lokalizacja
    // błędu — bez tego wyjątku każde takie zgłoszenie wyglądałoby na nasze.
    // Prawdziwy błąd skryptu inline ma numer linii i zostaje.
    function czyRamkaZastepcza(ramka, href) {
        return !ramka.lineno && !!href && ramka.filename === href;
    }

    // Odpowiednik Rollbarowego "(unknown)" / "{}": SDK Sentry opisuje gołe
    // zdarzenie (nie Error) tekstem "Event `Event` (type=error) captured as …".
    function czyPustyOpisSentry(wyjatek) {
        if (!wyjatek) {
            return false;
        }
        return (
            czyPustyOpis({ class: wyjatek.type, message: wyjatek.value }) ||
            (wyjatek.type === "Event" &&
                /^Event `Event` \(type=error\) captured as /.test(
                    wyjatek.value || "",
                ))
        );
    }

    // Chrome na iOS wstrzykuje w stronę skrypt Tłumacza Google, a WebKit
    // przypisuje jego ramkom adres strony i numery linii, których nasz HTML
    // nie ma. BPP-FRONTEND-2E i -5L: nieskończona rekurencja Ak ↔ Ck w kodzie
    // statystyk tłumacza (translate_http … m=el_main, linia 236; wszystkie
    // pozycje ze stosu zgadzają się z plikiem Google z 23.12.2026). Strony
    // poza /admin/ nie mają skryptów inline (docs/deweloper/csp.md), więc stos
    // w całości „w stronie” nie jest nasz. Celowo wąsko: tylko ten błąd i tylko
    // ta przeglądarka; nazw funkcji nie sprawdzamy, bo Google je zmienia.
    function czyRekurencjaChromeIOS(wyjatki, origin, href, userAgent) {
        if (!href || !/\bCriOS\//.test(userAgent || "")) {
            return false;
        }
        var strona = href.split("#")[0];
        if (strona.indexOf(origin + "/admin/") === 0) {
            return false;
        }
        return wyjatki.every(function (wyjatek) {
            var ramki = wyjatek && wyjatek.stacktrace && wyjatek.stacktrace.frames;
            return (
                Array.isArray(ramki) &&
                ramki.length > 0 &&
                wyjatek.type === "RangeError" &&
                /^Maximum call stack size exceeded/.test(wyjatek.value || "") &&
                ramki.every(function (ramka) {
                    return (
                        !!ramka &&
                        typeof ramka.filename === "string" &&
                        ramka.filename.split("#")[0] === strona
                    );
                })
            );
        });
    }

    function czyPominacSentry(event, origin, href, userAgent) {
        var wyjatki = event && event.exception && event.exception.values;
        // Brak wyjątku = komunikat wysłany świadomie (captureMessage).
        if (!Array.isArray(wyjatki) || !wyjatki.length || !origin) {
            return false;
        }
        if (czyRekurencjaChromeIOS(wyjatki, origin, href, userAgent)) {
            return true;
        }

        var sciezki = [];
        wyjatki.forEach(function (wyjatek) {
            var ramki = wyjatek && wyjatek.stacktrace && wyjatek.stacktrace.frames;
            (Array.isArray(ramki) ? ramki : []).forEach(function (ramka) {
                if (ramka && !czyRamkaZastepcza(ramka, href)) {
                    sciezki.push(ramka.filename);
                }
            });
        });
        return czyPominacOpis(
            sciezki,
            wyjatki.every(czyPustyOpisSentry),
            origin,
        );
    }

    // --- Roboty ----------------------------------------------------------------

    // Roboty renderujące strony (Baiduspider-render, Bytespider,
    // meta-webindexer…) wykonują nasz JavaScript, ale nie zawsze pobierają
    // wszystkie skrypty. Do GlitchTipa trafiał od nich zalew
    // "$ is not defined" / "jQuery is not defined" i "Paczka skryptów strony
    // nie zadziałała (brak jQuery)" — błędów, których nie zobaczy żaden
    // człowiek. Dla takiego User-Agenta SDK Sentry w ogóle nie startuje
    // (bledy-przegladarki-entry.js).
    //
    // Jedyne miejsce z listą wzorców — dopisuj tutaj. Porównanie bez względu
    // na wielkość liter.
    //
    // Celowo BEZ ogólnego "headless": Chromium uruchamiany przez Playwrighta
    // przedstawia się jako "HeadlessChrome", a test
    // integration_tests/test_minifikacja_stron.py sprawdza, że zgłoszenie
    // naprawdę wychodzi. Ogólne "bot" tylko jako osobne słowo albo przed "/"
    // ("Googlebot/2.1", "bot)"), żeby nie złapać telefonów marki Cubot
    // ("Android 10; CUBOT X30").
    var WZORCE_ROBOTOW = [
        "Baiduspider",
        "Bytespider",
        "meta-webindexer",
        "meta-externalagent",
        "Googlebot",
        "bingbot",
        "YandexBot",
        "AhrefsBot",
        "SemrushBot",
        "PetalBot",
        "Applebot",
        "GPTBot",
        "ClaudeBot",
        "CCBot",
        "DotBot",
        "MJ12bot",
        // Ogólne:
        "bot/",
        "\\bbot\\b",
        "spider",
        "crawler",
    ];
    var WZORZEC_ROBOTA = new RegExp(WZORCE_ROBOTOW.join("|"), "i");

    // Roboty z PODROBIONYM User-Agentem telefonu — przedstawiają się jak
    // Chrome, ale w kształcie, którego prawdziwy Chrome nie wysyła.
    // BPP-FRONTEND-38 (grudzień 2026, bpp.umlub.pl): scraper z ~12 tys. adresów
    // IP i stałą listą 10 UA, któremu urywa się pobieranie głównej paczki
    // skryptów — setki raportów „brak jQuery” i „django/grp is not defined”.
    //
    // - Chrome na iOS (CriOS) podaje pełną wersję („CriOS/159.0.8154.57”);
    //   „CriOS/151.0.0.0” to wersja przepisana z UA Chrome'a na komputer.
    // - Chrome na Androidzie od wersji 110 wysyła obcięty UA z zamrożonym
    //   „Android 10; K” zamiast modelu telefonu. Model + „Chrome/1xx.0.0.0”
    //   to sklejka. Starsze wersje (101–109: już .0.0.0, jeszcze z modelem)
    //   i przeglądarki z dodatkowym znacznikiem (SamsungBrowser, EdgA, wv)
    //   tu nie pasują — wzorzec jest zakotwiczony na całym UA.
    //
    // Sprawdzone na ruchu bpp.umlub.pl (238 tys. żądań HTML, 10–18.12.2026):
    // ludzie wysyłali wyłącznie pełne CriOS i „Android 10; K”.
    var PODROBIONE_UA = [
        /CriOS\/\d+\.0\.0\.0 /,
        new RegExp(
            "^Mozilla/5\\.0 \\(Linux; Android [\\d.]+; (?!K\\))[^;)]+\\) " +
                "AppleWebKit/537\\.36 \\(KHTML, like Gecko\\) " +
                "Chrome/(?:1[1-9]|[2-9]\\d)\\d\\.0\\.0\\.0 (?:Mobile )?" +
                "Safari/537\\.36$",
        ),
    ];

    function czyRobot(userAgent) {
        if (!userAgent || typeof userAgent !== "string") {
            return false;
        }
        return (
            WZORZEC_ROBOTA.test(userAgent) ||
            PODROBIONE_UA.some(function (wzorzec) {
                return wzorzec.test(userAgent);
            })
        );
    }

    root.bppFiltryBledow = {
        czyPominac: czyPominac,
        czyRobot: czyRobot,
        czyPominacSentry: czyPominacSentry,
        czyUzytecznaSciezka: czyUzytecznaSciezka,
    };
})(typeof window !== "undefined" ? window : this);
