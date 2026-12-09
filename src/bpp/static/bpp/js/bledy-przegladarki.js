// Opcje SDK Sentry dla błędów z przeglądarki. Osobno od punktu wejścia
// (bledy-przegladarki-entry.js), żeby dało się je testować bez startu SDK.
import {
    breadcrumbsIntegration,
    dedupeIntegration,
    eventFiltersIntegration,
    functionToStringIntegration,
    globalHandlersIntegration,
    httpContextIntegration,
    linkedErrorsIntegration,
} from "@sentry/browser";

import "./filtry-bledow.js";
import { wyczyscZdarzenie, zdarzenieAwaryjne } from "./czyszczenie-zdarzen.js";

function czyPominac(event) {
    try {
        return window.bppFiltryBledow.czyPominacSentry(
            event,
            window.location.origin,
            window.location.href,
        );
    } catch (e) {
        // Błąd w samym filtrze NIE może wyciszyć raportu (jak w rollbar.html).
        console.warn("BPP: filtr błędów zawiódł, zgłaszam bez filtrowania", e);
        return false;
    }
}

// Czy User-Agent należy do robota. Błąd w filtrze nie może wyłączyć
// raportowania ludziom — wtedy traktujemy przeglądarkę jak zwykłą.
export function czyRobot(userAgent) {
    try {
        return window.bppFiltryBledow.czyRobot(userAgent);
    } catch (e) {
        console.warn("BPP: rozpoznawanie robotów zawiodło, raportuję", e);
        return false;
    }
}

export function beforeSend(event) {
    if (czyPominac(event)) {
        return null;
    }
    try {
        return wyczyscZdarzenie(event);
    } catch (e) {
        console.warn("BPP: czyszczenie zgłoszenia zawiodło, wysyłam okrojone", e);
        return zdarzenieAwaryjne(event);
    }
}

export function opcje(konfiguracja) {
    return {
        dsn: konfiguracja.dsn,
        environment: konfiguracja.environment,
        release: konfiguracja.release,
        initialScope: { tags: { DJANGO_BPP_HOSTNAME: konfiguracja.hostname } },
        // SDK v11 nie ma już sendDefaultPii, a dataCollection domyślnie zbiera
        // WSZYSTKO — odpowiednikiem dawnego `false` jest jawne wyłączenie.
        dataCollection: {
            userInfo: false,
            cookies: false,
            httpHeaders: { request: { allow: ["Referer", "User-Agent"] }, response: false },
            httpBodies: [],
            urlQueryParams: false,
            stackFrameVariables: false,
            frameContextLines: 0,
        },
        // Jawna lista zamiast domyślnej. Celowo bez:
        // - consoleIntegration: argumenty console.* to dowolne dane strony,
        // - browserApiErrorsIntegration: owija callbacki, więc dokłada ramki
        //   z naszego origin do błędów obcych skryptów (filtr uznałby je za
        //   nasze); te błędy i tak łapie window.onerror,
        // - browserSessionIntegration: dodatkowe żądanie na każdą odsłonę,
        // - cultureContextIntegration, conversationIdIntegration: zbędne.
        defaultIntegrations: [
            eventFiltersIntegration(),
            functionToStringIntegration(),
            breadcrumbsIntegration(),
            globalHandlersIntegration(),
            linkedErrorsIntegration(),
            dedupeIntegration(),
            httpContextIntegration(),
        ],
        sendClientReports: false,
        beforeSend,
    };
}
