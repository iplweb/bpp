/*
 * Okno „Moje / Systemowe wartości domyślne” (django-formdefaults) — wersja BPP.
 *
 * Zastępuje `formdefaults/modal.js` z pakietu (base.html ładuje ten plik
 * zamiast pakietowego). Pakietowy skrypt po udanym zapisie po cichu zamykał
 * okno, więc użytkownik nie wiedział, czy cokolwiek się zapisało; błąd HTTP
 * (403/404/500) wstawiał do okna całą stronę błędu, a zerwane połączenie
 * kończyło się niczym.
 *
 * Tutaj:
 * - na czas zapisu przycisk jest zablokowany i ma napis „Zapisywanie…”,
 * - po zapisie okno zostaje otwarte z komunikatem o sukcesie,
 * - błąd walidacji pokazuje formularz z zaznaczonymi polami i komunikatem,
 * - pozostałe błędy (brak uprawnień, wygasła sesja, błąd serwera, brak sieci)
 *   dają czytelny komunikat, a formularz zostaje bez zmian.
 *
 * Komunikaty są wstawiane jako tekst (textContent). Jako HTML wstawiany jest
 * wyłącznie fragment okna renderowany przez szablon
 * `formdefaults/_modal_fragment.html` — i tylko gdy odpowiedź go zawiera.
 */
(function () {
    "use strict";

    var ZAPISYWANIE = "Zapisywanie…";
    var ZAPISANO = "Zapisano wartości domyślne. Zostaną użyte przy kolejnym " +
        "otwarciu formularza.";
    var BLEDY_WALIDACJI = "Nie zapisano — popraw zaznaczone pola.";
    // Prefiksy komunikatów błędów, zależnie od tego, co się nie udało.
    var NIE_ZAPISANO = "Nie zapisano";
    var NIE_OTWARTO = "Nie udało się otworzyć okna wartości domyślnych";

    function findHost(button) {
        var sibling = button.parentElement &&
            button.parentElement.querySelector(".fd-modal-host");
        return sibling || document.querySelector(".fd-modal-host");
    }

    function close(host) {
        host.replaceChildren();
        host.hidden = true;
    }

    function csrfToken(form) {
        var pole = form && form.querySelector("[name=csrfmiddlewaretoken]");
        if (pole && pole.value) {
            return pole.value;
        }
        var match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
        return match ? match[1] : "";
    }

    // Fragment okna z odpowiedzi serwera albo null, gdy odpowiedź nie jest
    // fragmentem (np. strona logowania po przekierowaniu, strona błędu).
    // <template> nie wykonuje skryptów ani nie ładuje obrazków.
    function fragmentOkna(html) {
        var tpl = document.createElement("template");
        // xss-ok: fragment wyrenderowany przez szablon BPP (autoescape), <template> nie wykonuje skryptów
        tpl.innerHTML = html;
        if (!tpl.content.querySelector(".fd-modal-backdrop")) {
            return null;
        }
        return tpl.content;
    }

    function komunikatBledu(prefiks, resp) {
        var powod;
        if (!resp) {
            powod = "brak połączenia z serwerem. Sprawdź połączenie " +
                "i spróbuj ponownie.";
        } else if (resp.redirected) {
            powod = "sesja wygasła. Zaloguj się ponownie (np. w nowej karcie) " +
                "i spróbuj jeszcze raz.";
        } else if (resp.status === 403) {
            powod = "brak uprawnień. Jeśli sesja wygasła, zaloguj się ponownie.";
        } else if (resp.status === 404) {
            powod = "ten formularz nie jest już dostępny. Odśwież stronę.";
        } else if (resp.status >= 500) {
            powod = "wystąpił błąd serwera. Spróbuj ponownie za chwilę.";
        } else {
            powod = "nieoczekiwana odpowiedź serwera (kod " + resp.status +
                "). Spróbuj ponownie.";
        }
        return prefiks + " — " + powod;
    }

    function ustawStatus(host, tekst, rodzaj) {
        var status = host.querySelector("[data-fd-status]");
        if (!status) {
            return;
        }
        status.textContent = tekst;
        status.classList.remove("fd-status-ok", "fd-status-blad");
        if (rodzaj) {
            status.classList.add("fd-status-" + rodzaj);
        }
    }

    // Okno z samym komunikatem — gdy nie da się otworzyć formularza.
    function oknoZKomunikatem(host, tekst) {
        var backdrop = document.createElement("div");
        backdrop.className = "fd-modal-backdrop";
        var modal = document.createElement("div");
        modal.className = "fd-modal";
        modal.setAttribute("role", "dialog");
        modal.setAttribute("aria-modal", "true");
        var zamknij = document.createElement("button");
        zamknij.type = "button";
        zamknij.className = "fd-modal-close";
        zamknij.setAttribute("aria-label", "Zamknij");
        zamknij.textContent = "×";
        var p = document.createElement("p");
        p.className = "fd-status fd-status-blad";
        p.setAttribute("role", "alert");
        p.textContent = tekst;
        modal.append(zamknij, p);
        backdrop.append(modal);
        host.replaceChildren(backdrop);
        host.hidden = false;
    }

    async function otworz(btn) {
        var url = btn.dataset.fdUrl;
        var host = findHost(btn);
        if (!host) {
            return;
        }
        host.dataset.fdUrl = url;
        var resp;
        try {
            resp = await fetch(url, {
                credentials: "same-origin",
                headers: {"X-Requested-With": "XMLHttpRequest"},
            });
        } catch (err) {
            // fetch odrzuca obietnicę tylko przy błędzie sieci.
            console.error("formdefaults: nie udało się pobrać okna", err);
            oknoZKomunikatem(host, komunikatBledu(NIE_OTWARTO, null));
            return;
        }
        var fragment = resp.ok && !resp.redirected ?
            fragmentOkna(await resp.text()) : null;
        if (!fragment) {
            oknoZKomunikatem(host, komunikatBledu(NIE_OTWARTO, resp));
            return;
        }
        host.replaceChildren(fragment);
        host.hidden = false;
    }

    function zablokuj(form, przycisk) {
        form.dataset.fdZapisywanie = "1";
        form.setAttribute("aria-busy", "true");
        if (przycisk) {
            przycisk.dataset.fdNapis = przycisk.textContent;
            przycisk.textContent = ZAPISYWANIE;
            przycisk.disabled = true;
        }
    }

    function odblokuj(form, przycisk) {
        delete form.dataset.fdZapisywanie;
        form.removeAttribute("aria-busy");
        if (przycisk) {
            przycisk.textContent = przycisk.dataset.fdNapis || przycisk.textContent;
            przycisk.disabled = false;
        }
    }

    async function zapisz(form) {
        var host = form.closest(".fd-modal-host");
        if (!host || form.dataset.fdZapisywanie) {
            return;
        }
        // Na produkcji minifikacja HTML usuwa z <button> domyślne type="submit".
        var przycisk = form.querySelector('button:not([type]), [type="submit"]');
        var dane = new FormData(form);
        zablokuj(form, przycisk);
        ustawStatus(host, ZAPISYWANIE, null);

        var resp;
        try {
            resp = await fetch(host.dataset.fdUrl, {
                method: "POST",
                body: dane,
                credentials: "same-origin",
                headers: {
                    "X-Requested-With": "XMLHttpRequest",
                    "X-CSRFToken": csrfToken(form),
                },
            });
        } catch (err) {
            console.error("formdefaults: zapis nie doszedł do serwera", err);
            odblokuj(form, przycisk);
            ustawStatus(host, komunikatBledu(NIE_ZAPISANO, null), "blad");
            return;
        }

        // 200 = zapisano, 400 = błędy walidacji; oba zwracają fragment okna.
        var fragment = null;
        if (!resp.redirected && (resp.ok || resp.status === 400)) {
            fragment = fragmentOkna(await resp.text());
        }
        if (!fragment) {
            odblokuj(form, przycisk);
            ustawStatus(host, komunikatBledu(NIE_ZAPISANO, resp), "blad");
            return;
        }
        host.replaceChildren(fragment);
        if (resp.ok) {
            ustawStatus(host, ZAPISANO, "ok");
        } else {
            ustawStatus(host, BLEDY_WALIDACJI, "blad");
        }
    }

    document.addEventListener("click", function (e) {
        var btn = e.target.closest && e.target.closest(".fd-edit-btn");
        if (btn) {
            otworz(btn);
            return;
        }
        var closeEl = e.target.closest && e.target.closest(".fd-modal-close");
        if (closeEl) {
            var host2 = closeEl.closest(".fd-modal-host");
            if (host2) {
                close(host2);
            }
            return;
        }
        if (e.target.classList && e.target.classList.contains("fd-modal-backdrop")) {
            var host3 = e.target.closest(".fd-modal-host");
            if (host3) {
                close(host3);
            }
        }
    });

    document.addEventListener("keydown", function (e) {
        if (e.key === "Escape") {
            document.querySelectorAll(".fd-modal-host:not([hidden])").forEach(close);
        }
    });

    document.addEventListener("submit", function (e) {
        var form = e.target.closest && e.target.closest("[data-fd-form]");
        if (!form) {
            return;
        }
        e.preventDefault();
        zapisz(form);
    });

    function autoCheckOverride(e) {
        var fieldRow = e.target.closest && e.target.closest(".fd-field");
        if (!fieldRow) {
            return;
        }
        if (e.target.classList &&
            e.target.classList.contains("fd-override-checkbox")) {
            return;
        }
        var checkbox = fieldRow.querySelector(".fd-override-checkbox");
        if (checkbox && !checkbox.checked) {
            checkbox.checked = true;
        }
    }

    document.addEventListener("input", autoCheckOverride);
    document.addEventListener("change", autoCheckOverride);
})();
