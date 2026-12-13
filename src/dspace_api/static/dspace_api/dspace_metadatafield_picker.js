/*
 * Wybór nazwy pola DSpace w mapowaniu pól (inline w adminie uczelni).
 *
 * Pole `pole_dspace` to zwykły <input> tekstowy (to on idzie w formularzu).
 * Skrypt chowa go i pokazuje obok Select2 — ten sam wygląd co inne pola
 * wyboru w adminie (lista przeglądarki z <datalist> wyglądała obco
 * i mieszała się z autouzupełnianiem przeglądarki). Listę pól z rejestru
 * metadanych DSpace (`metadatafields/?uczelnia=<id>`; zapisana w BPP, więc
 * bez zapytania do DSpace) pobieramy raz, zaraz po wczytaniu strony;
 * wpisany tekst ją filtruje. Można też wpisać
 * pole spoza listy (`tags`) — zapis i tak sprawdza je w rejestrze.
 * Gdy DSpace nie odpowiada, lista pokazuje tylko wpisany tekst, a pod
 * polem pojawia się krótki komunikat. Nowe wiersze („Dodaj kolejne”)
 * dostają Select2 przez zdarzenie `formset:added` (grappelli wysyła je
 * i jako zdarzenie jQuery, i natywne — atrybut chroni przed podwójnym
 * podpięciem).
 */
(function ($) {
    "use strict";

    var listy = {}; // url → Promise<{pola: [...], blad: string|null}>

    function pobierz(url) {
        if (!listy[url]) {
            listy[url] = fetch(url, { credentials: "same-origin" })
                .then(function (resp) {
                    return resp.json();
                })
                .then(function (data) {
                    var pola = (data && data.fields) || [];
                    if (data && data.error) {
                        return { pola: [], blad: data.error };
                    }
                    if (!pola.length) {
                        return {
                            pola: [],
                            blad: "DSpace nie zwrócił żadnych pól — wpisz nazwę ręcznie.",
                        };
                    }
                    return { pola: pola, blad: null };
                })
                .catch(function () {
                    return {
                        pola: [],
                        blad: "Nie udało się pobrać listy pól z DSpace — wpisz nazwę ręcznie.",
                    };
                });
        }
        return listy[url];
    }

    function pokazBlad($select, komunikat) {
        if ($select.data("dspace-blad")) {
            return;
        }
        $select.data("dspace-blad", true);
        $("<p>", {
            class: "grp-help dspace-metadatafield-status",
            text: komunikat,
        }).insertAfter($select.next(".select2"));
    }

    function podepnij(input) {
        var url = input.getAttribute("data-metadatafields-url");
        if (
            !url ||
            input.getAttribute("data-dspace-select2") ||
            input.name.indexOf("__prefix__") !== -1 // wzorzec pustego wiersza
        ) {
            return;
        }
        input.setAttribute("data-dspace-select2", "1");
        // Pobieramy od razu, żeby pierwsze otwarcie listy nie czekało
        // (gdy uczelnia nie ma jeszcze zapisanej listy, serwer pobiera ją
        // wtedy z DSpace — to trwa kilka sekund).
        pobierz(url);

        var $select = $("<select>", { class: "dspace-metadatafield-select" });
        if (input.value) {
            $select.append(new Option(input.value, input.value, true, true));
        }
        $(input).hide().after($select);

        $select.select2({
            tags: true,
            allowClear: true,
            placeholder: "schemat.element[.kwalifikator]",
            width: "24em",
            language: {
                searching: function () {
                    return "Pobieranie pól z DSpace…";
                },
                noResults: function () {
                    return "Brak pasujących pól";
                },
                errorLoading: function () {
                    return "Nie udało się pobrać listy pól";
                },
            },
            // Wpisany tekst (nowe pole spoza rejestru) na końcu listy, nie
            // na początku — Enter wybiera wtedy pierwsze pasujące pole DSpace.
            insertTag: function (dane, tag) {
                dane.push(tag);
            },
            ajax: {
                delay: 0,
                transport: function (params, sukces) {
                    var szukane = ((params.data && params.data.term) || "").toLowerCase();
                    pobierz(url).then(function (wynik) {
                        if (wynik.blad) {
                            pokazBlad($select, wynik.blad);
                        }
                        sukces({
                            results: wynik.pola
                                .filter(function (nazwa) {
                                    return nazwa.toLowerCase().indexOf(szukane) !== -1;
                                })
                                .slice(0, 200)
                                .map(function (nazwa) {
                                    return { id: nazwa, text: nazwa };
                                }),
                        });
                    });
                    return { abort: function () {} };
                },
            },
        });
        $select.on("change", function () {
            input.value = $select.val() || "";
        });
    }

    function podepnijWszystkie(kontener) {
        $(kontener)
            .find("input.dspace-metadatafield-picker")
            .addBack("input.dspace-metadatafield-picker")
            .each(function () {
                podepnij(this);
            });
    }

    $(function () {
        podepnijWszystkie(document);
    });
    $(document).on("formset:added", function (ev, $wiersz) {
        podepnijWszystkie($wiersz || ev.target);
    });
    document.addEventListener("formset:added", function (ev) {
        podepnijWszystkie(ev.target);
    });
})(django.jQuery);
