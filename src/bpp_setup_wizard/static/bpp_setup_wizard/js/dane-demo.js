/**
 * Kreator — krok „dane demo”: blokada podwójnego wysłania formularza
 * generowania (serwer i tak uruchomi je tylko raz) i odpytywanie o postęp
 * generowania. Dawniej dwa skrypty inline w dane_demo.html; każda część
 * działa tylko, gdy na stronie jest jej element.
 */
(function () {
    var formularz = document.querySelector(".bpp-setup-wizard__form-generuj");
    if (formularz) {
        formularz.addEventListener("submit", function (ev) {
            // Na produkcji minifikacja HTML usuwa z <button> domyślne type="submit".
            var btn = ev.target.querySelector('button:not([type]), [type="submit"]');
            if (btn.disabled) { ev.preventDefault(); return; }
            btn.disabled = true;
        });
    }
})();

(function () {
    var box = document.getElementById("postep-generowania");
    if (!box) { return; }
    var pasek = box.querySelector("[role=progressbar]");
    var wypelnienie = box.querySelector(".bpp-setup-wizard__pasek-wypelnienie");
    function pokaz(sel, widoczny) {
        box.querySelector(sel).hidden = !widoczny;
    }
    function ustawOpisy(o) {
        pokaz("[data-opisy]", !!o);
        if (!o) { return; }
        var p = box.querySelector("[data-opisy-pasek]");
        p.firstElementChild.style.width = o.procent + "%";
        p.setAttribute("aria-valuenow", o.procent);
        box.querySelector("[data-opisy-procent]").textContent = o.procent;
    }
    function odpytaj() {
        fetch(box.dataset.url, {
            credentials: "same-origin",
            headers: {"Accept": "application/json"}
        }).then(function (r) {
            if (!r.ok) { throw new Error("HTTP " + r.status); }
            return r.json();
        }).then(function (d) {
            pokaz("[data-brak-polaczenia]", false);
            ustawOpisy(d.opisy);
            if (d.stan === "FINISHED_OK") {
                wypelnienie.style.width = "100%";
                pasek.setAttribute("aria-valuenow", "100");
                box.querySelector("[data-procent]").textContent = "100";
                box.querySelector("[data-opis]").textContent = d.opis;
                box.querySelector("[data-link-dalej]").href = d.url_dalej;
                pokaz("[data-gotowe]", true);
                setTimeout(function () {
                    window.location.href = d.url_dalej;
                }, 1500);
                return;
            }
            if (!d.w_toku) {
                // Błąd albo przerwanie — serwer pokaże właściwy ekran.
                window.location.href = d.url_kroku || window.location.href;
                return;
            }
            wypelnienie.style.width = d.procent + "%";
            pasek.setAttribute("aria-valuenow", d.procent);
            box.querySelector("[data-procent]").textContent = d.procent;
            if (d.opis) {
                box.querySelector("[data-opis]").textContent = d.opis;
            }
            pokaz("[data-zawieszone]", d.zawieszone);
            setTimeout(odpytaj, 2000);
        }).catch(function () {
            pokaz("[data-brak-polaczenia]", true);
            setTimeout(odpytaj, 5000);
        });
    }
    setTimeout(odpytaj, 1000);
})();
