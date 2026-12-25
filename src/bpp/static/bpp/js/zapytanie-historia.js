/**
 * „Szukaj zapytaniem”: historia ostatnich zapytań (localStorage).
 *
 * Dawniej skrypt inline w bpp/zapytanie.html. Ostatnio wykonane zapytanie
 * (model, treść, liczba wyników) przychodzi w atrybutach data-* elementu
 * #zapytanie-ostatnie — tylko gdy strona pokazuje wyniki.
 */
(function () {
    var el = document.getElementById("zapytanie-ostatnie");
    if (el) {
        window.bppZapytanieLast = {
            model: el.dataset.model,
            query: el.dataset.query,
            count: parseInt(el.dataset.count, 10) || 0
        };
    }
})();
(function() {
    var KEY = "bpp:zapytanie:history";
    var MAX = 20;

    // FD 669: teksty po polsku jako msgid; po angielsku z katalogu
    // jsi18n-en.js (window.gettext).
    function _(tekst) {
        return window.gettext ? window.gettext(tekst) : tekst;
    }
    function jezyk() {
        return document.documentElement.lang === "en" ? "en-GB" : "pl-PL";
    }

    function load() {
        try {
            var raw = localStorage.getItem(KEY);
            return raw ? JSON.parse(raw) : [];
        } catch (e) {
            return [];
        }
    }
    function save(arr) {
        try {
            localStorage.setItem(KEY, JSON.stringify(arr));
        } catch (e) {
            // quota / disabled — ignore
        }
    }

    function fmtRelative(ts) {
        var diff = (Date.now() - ts) / 1000;
        if (diff < 60) return _("przed chwilą");
        if (diff < 3600) return _("%s min temu").replace("%s", Math.floor(diff / 60));
        if (diff < 86400) return _("%s godz. temu").replace("%s", Math.floor(diff / 3600));
        if (diff < 7 * 86400) return _("%s dni temu").replace("%s", Math.floor(diff / 86400));
        var d = new Date(ts);
        return d.toLocaleDateString(jezyk());
    }

    function fmtCount(n) {
        if (typeof n !== "number") return "—";
        return n.toLocaleString(jezyk());
    }

    function recordCurrent() {
        if (!window.bppZapytanieLast) return;
        var L = window.bppZapytanieLast;
        if (!L.query) return;
        var arr = load();
        arr = arr.filter(function(x) {
            return !(x.model === L.model && x.query === L.query);
        });
        arr.unshift({
            model: L.model,
            query: L.query,
            count: L.count,
            ts: Date.now()
        });
        if (arr.length > MAX) arr.length = MAX;
        save(arr);
    }

    function buildRow(item) {
        var tr = document.createElement("tr");

        var modelTd = document.createElement("td");
        modelTd.textContent = item.model;

        var queryTd = document.createElement("td");
        var link = document.createElement("a");
        link.href = "?model=" + encodeURIComponent(item.model) +
            "&query=" + encodeURIComponent(item.query);
        link.className = "history-query";
        link.title = _("Kliknij, aby przywrócić to zapytanie");
        link.textContent = item.query;
        queryTd.appendChild(link);

        var countTd = document.createElement("td");
        countTd.className = "history-count-cell";
        countTd.textContent = fmtCount(item.count);

        var timeTd = document.createElement("td");
        timeTd.title = new Date(item.ts).toLocaleString(jezyk());
        timeTd.textContent = fmtRelative(item.ts);

        var actionsTd = document.createElement("td");
        var rm = document.createElement("button");
        rm.type = "button";
        rm.className = "history-remove";
        rm.title = _("Usuń ten wpis z historii");
        rm.setAttribute("aria-label", _("Usuń wpis"));
        rm.textContent = "✕"; // ✕
        rm.dataset.ts = String(item.ts);
        rm.addEventListener("click", function(e) {
            e.preventDefault();
            e.stopPropagation();
            var ts = Number(this.dataset.ts);
            save(load().filter(function(x) { return x.ts !== ts; }));
            render();
        });
        actionsTd.appendChild(rm);

        tr.appendChild(modelTd);
        tr.appendChild(queryTd);
        tr.appendChild(countTd);
        tr.appendChild(timeTd);
        tr.appendChild(actionsTd);
        return tr;
    }

    function render() {
        var arr = load();
        var container = document.getElementById("zapytanie-history");
        var tbody = document.getElementById("zapytanie-history-tbody");
        var counter = document.getElementById("zapytanie-history-count");
        if (!container || !tbody || !counter) return;

        counter.textContent = arr.length;
        tbody.replaceChildren();
        if (arr.length === 0) {
            container.style.display = "none";
            return;
        }
        container.style.display = "";
        arr.forEach(function(item) {
            tbody.appendChild(buildRow(item));
        });
    }

    document.addEventListener("DOMContentLoaded", function() {
        recordCurrent();
        render();

        var clearBtn = document.getElementById("zapytanie-history-clear");
        if (clearBtn) {
            clearBtn.addEventListener("click", function() {
                if (window.confirm(_("Wyczyścić całą historię zapytań?"))) {
                    save([]);
                    render();
                }
            });
        }
    });
})();
