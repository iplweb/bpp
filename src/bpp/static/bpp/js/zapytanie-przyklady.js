/**
 * „Szukaj zapytaniem”: klikalne przykłady zapytań w panelu pomocy.
 * Dawniej skrypt inline w bpp/zapytanie.html.
 */
(function() {

    // FD 669: teksty po polsku jako msgid; po angielsku z katalogu
    // jsi18n-en.js (window.gettext).
    function _(tekst) {
        return window.gettext ? window.gettext(tekst) : tekst;
    }
    // === Klikalne przyklady zapytan ============================================
    // Tagujemy <ul> w sublevel-ach (poza "Wskazowki") klasa .examples i
    // przypisujemy data-model do kazdego <code> wg poprzedzajacego <em>Rekord:</em>
    // / <em>Autor:</em> naglowka. Klik wstawia query do textarea + przelacza model
    // przez change-event radio (co tryguje dql.loadIntrospections w drugim IIFE).
    function setupExamples() {
        document.querySelectorAll(".zapytanie-help-sublevel")
            .forEach(function(level) {
                var summary = level.querySelector("summary");
                if (summary && /Wskaz[oó]wki/i.test(summary.textContent)) return;
                var currentModel = null;
                // querySelectorAll daje elementy w kolejnosci dokumentu.
                level.querySelectorAll("p > em, ul").forEach(function(el) {
                    if (el.tagName === "EM") {
                        var t = el.textContent;
                        if (/Autor/i.test(t)) currentModel = "autor";
                        else if (/Rekord/i.test(t)) currentModel = "rekord";
                    } else {
                        el.classList.add("examples");
                        el.querySelectorAll("li > code, li > br + code, li code")
                            .forEach(function(code) {
                                if (!currentModel) return;
                                if (code.dataset.model) return; // raz
                                code.dataset.model = currentModel;
                                code.setAttribute("role", "button");
                                code.setAttribute("tabindex", "0");
                                code.title =
                                    _("Kliknij, aby wstawić do zapytania (model: %s)")
                                        .replace("%s", currentModel);
                            });
                    }
                });
            });
    }

    function applyExample(code) {
        var query = code.textContent.trim();
        var model = code.dataset.model;
        if (!query || !model) return;
        var radio = document.querySelector(
            'input[name="model"][value="' + model + '"]'
        );
        if (radio && !radio.checked) {
            radio.checked = true;
            // bubbling change event -> drugi IIFE robi dql.loadIntrospections
            radio.dispatchEvent(new Event("change", {bubbles: true}));
        }
        var ta = document.getElementById("id_query");
        if (ta) {
            ta.value = query;
            // 'input' -> highlight.js przemalowuje nakladke (samo ustawienie
            // .value go nie odpala).
            ta.dispatchEvent(new Event("input", {bubbles: true}));
            ta.focus();
            ta.setSelectionRange(query.length, query.length);
            // scroll do formularza zeby user widzial co sie wstawilo
            ta.scrollIntoView({behavior: "smooth", block: "center"});
        }
    }

    // === Klikalne wiersze tabeli wynikow ========================================
    function setupResultRowClicks() {
        document.addEventListener("click", function(e) {
            var tr = e.target.closest("tr[data-href]");
            if (!tr) return;
            // pomin gdy klik na link/przycisk w wierszu — one maja wlasna logike
            if (e.target.closest("a, button")) return;
            var href = tr.dataset.href;
            if (!href) return;
            window.open(href, "_blank", "noopener");
        });
    }

    document.addEventListener("DOMContentLoaded", function() {
        setupExamples();
        setupResultRowClicks();

        // Delegowany click na <code data-model> w pomocy.
        document.addEventListener("click", function(e) {
            var code = e.target.closest(
                ".zapytanie-help-sublevel ul.examples code[data-model]"
            );
            if (!code) return;
            e.preventDefault();
            applyExample(code);
        });
        // Keyboard (Enter/Space) dla a11y.
        document.addEventListener("keydown", function(e) {
            if (e.key !== "Enter" && e.key !== " ") return;
            var code = e.target.closest(
                ".zapytanie-help-sublevel ul.examples code[data-model]"
            );
            if (!code) return;
            e.preventDefault();
            applyExample(code);
        });
    });
})();
