// Edycja własnego profilu: zapis bez przeładowania strony przy błędach, żeby
// nie zgubić wybranego zdjęcia. Bez JS formularz wysyła się zwyczajnie.
(function () {
    "use strict";
    var form = document.getElementById("profil-edycja-form");
    if (!form) return;
    var podsumowanie = form.querySelector("[data-bledy-podsumowanie]");

    function pokazBledy(pola) {
        form.querySelectorAll("[data-bledy]").forEach(function (miejsce) {
            var bledy = pola[miejsce.dataset.bledy] || [];
            var lista = document.createElement("ul");
            lista.className = "errorlist";
            bledy.forEach(function (tekst) {
                var li = document.createElement("li");
                li.textContent = tekst;
                lista.appendChild(li);
            });
            miejsce.replaceChildren();
            if (bledy.length) miejsce.appendChild(lista);
            // Nie form.elements: ramka części ma id równe nazwie pola.
            var pole = form.querySelector(
                '[name="' + miejsce.dataset.bledy + '"]'
            );
            if (!pole) return;
            if (bledy.length) pole.setAttribute("aria-invalid", "true");
            else pole.removeAttribute("aria-invalid");
        });
    }

    function przewinDoPodsumowania() {
        window.bpp.scrollToVisible(podsumowanie);
        podsumowanie.focus({ preventScroll: true });
    }

    function pokazAwarie(tekst) {
        var ramka = document.createElement("div");
        ramka.className = "callout alert";
        ramka.setAttribute("role", "alert");
        ramka.textContent = tekst;
        podsumowanie.replaceChildren(ramka);
        przewinDoPodsumowania();
    }

    async function zapisz(dane) {
        var odpowiedz = await fetch(form.action, {
            method: "POST",
            headers: { "X-Requested-With": "XMLHttpRequest" },
            body: dane,
        });
        if (odpowiedz.redirected) {
            // Wygasła sesja — strona logowania.
            window.location.assign(odpowiedz.url);
        } else if (odpowiedz.status === 422) {
            var bledy = await odpowiedz.json();
            // xss-ok: podsumowanie to szablon _profil_bledy.html z autoescape
            podsumowanie.innerHTML = bledy.podsumowanie;
            pokazBledy(bledy.pola);
            przewinDoPodsumowania();
        } else if (odpowiedz.ok) {
            var wynik = await odpowiedz.json();
            // Ten sam adres z inną kotwicą nie przeładowałby strony.
            window.history.replaceState(null, "", wynik.adres);
            window.location.reload();
        } else {
            pokazAwarie(
                odpowiedz.status === 413
                    ? "Nie zapisano zmian — plik jest za duży."
                    : "Nie zapisano zmian — błąd serwera (kod " +
                          odpowiedz.status + "). Spróbuj ponownie."
            );
        }
    }

    form.addEventListener("submit", function (e) {
        // Podgląd wysyła się zwyczajnie — do ramki w okienku.
        if (e.submitter && e.submitter.hasAttribute("data-podglad-strony")) return;
        e.preventDefault();
        // TinyMCE przepisuje treść do pola w swojej obsłudze „submit”, która
        // może zadziałać dopiero po naszej.
        if (window.tinymce) window.tinymce.triggerSave();
        var dane = new FormData(form);
        if (e.submitter && e.submitter.name) {
            dane.append(e.submitter.name, e.submitter.value);
        }
        // „Zapisano.” po poprzednim zapisie nie dotyczy tego, co trwa.
        form.querySelectorAll(".callout.success").forEach(function (k) { k.remove(); });
        // Na produkcji minifikacja HTML usuwa z <button> domyślne type="submit".
        var przyciski = form.querySelectorAll('button:not([type]), [type="submit"]');
        przyciski.forEach(function (p) { p.disabled = true; });
        zapisz(dane)
            .catch(function (blad) {
                console.error("Zapis profilu nie powiódł się", blad);
                pokazAwarie(
                    "Nie zapisano zmian — brak połączenia z serwerem. " +
                        "Spróbuj ponownie."
                );
            })
            .finally(function () {
                przyciski.forEach(function (p) { p.disabled = false; });
            });
    });
})();
