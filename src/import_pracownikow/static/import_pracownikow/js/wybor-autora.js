// Podgląd importu pracowników: leniwy Select2 wyboru autora w wierszach
// i radia „Pomiń” / „Utwórz” / „Dopasuj”. Przeniesione ze skryptu inline
// importpracownikowrow_list.html (CSP bez 'unsafe-inline').
(function () {
    if (window.__bppImportAutorPicker) return;
    window.__bppImportAutorPicker = true;
    // Tekst podpowiedzi (z tłumaczeniem) z atrybutu data-* tagu <script>.
    var placeholder = (document.currentScript
        && document.currentScript.getAttribute("data-placeholder")) || "";

    function initPicker(wrap) {
        var sel = wrap.querySelector("select[data-autocomplete-url]");
        if (!sel || sel.dataset.select2Init || !window.jQuery) return;
        sel.dataset.select2Init = "1";
        window.jQuery(sel).select2({
            width: "220px",
            ajax: {
                url: sel.dataset.autocompleteUrl,
                dataType: "json",
                delay: 250,
                data: function (params) { return {q: params.term, page: params.page}; },
                processResults: function (data) { return data; }
            },
            minimumInputLength: 2,
            placeholder: placeholder,
            allowClear: true,
            language: "pl"
        });
        // htmx słucha natywnego "change" (addEventListener); Select2
        // emituje "change" przez system zdarzeń jQuery, którego natywny
        // listener NIE łapie → POST dopasuj-autora nigdy nie leciał, a
        // wybór autora „nie zapisywał się". Mostek: na select2:select /
        // select2:unselect wystrzel natywny "change", który htmx podłapie
        // i wykona hx-post (bubbles, bo formularz jest rodzicem selecta).
        window.jQuery(sel).on(
            "select2:select select2:unselect",
            function () {
                sel.dispatchEvent(
                    new Event("change", { bubbles: true })
                );
            }
        );
    }

    document.addEventListener("click", function (e) {
        var toggle = e.target.closest(".js-zmien-autora");
        if (!toggle) return;
        e.preventDefault();
        var wrap = toggle.parentElement.querySelector(".js-autor-picker");
        if (!wrap) return;
        wrap.hidden = false;
        toggle.style.display = "none";
        initPicker(wrap);
    });

    // Radio „Pomiń” / „Utwórz” (wiersz brak) → zdarzenie
    // „brak-wybor”, na które formularz wiersza wysyła hx-post.
    document.addEventListener("change", function (e) {
        var radio = e.target.closest(".js-brak-radio-post");
        if (!radio || !radio.form || !window.htmx) return;
        window.htmx.trigger(radio.form, "brak-wybor");
    });

    // Radio „Dopasuj do istniejącego" (wiersz brak) odsłania
    // leniwy Select2. Picker jest rodzeństwem formularza-radia w
    // .import-autor-akcje, więc szukamy go w tym kontenerze.
    document.addEventListener("change", function (e) {
        var radio = e.target.closest(".js-brak-radio-dopasuj");
        if (!radio || !radio.checked) return;
        var akcje = radio.closest(".import-autor-akcje");
        var wrap = akcje &&
            akcje.querySelector(".js-autor-picker");
        if (!wrap) return;
        wrap.hidden = false;
        initPicker(wrap);
    });

    document.body.addEventListener("htmx:afterSettle", function (e) {
        var scope = (e.detail && e.detail.target) || document;
        scope
            .querySelectorAll(".js-autor-picker:not([hidden])")
            .forEach(initPicker);
    });
})();
