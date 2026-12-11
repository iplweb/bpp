/*
 * Podpowiedzi nazw pól DSpace w mapowaniu pól (inline w adminie uczelni).
 *
 * Progressive enhancement: pole `pole_dspace` to zwykły <input> tekstowy.
 * Przy pierwszym wejściu w takie pole skrypt pobiera z admina
 * (`metadatafields/?uczelnia=<id>`) listę pól z rejestru metadanych DSpace
 * i podpina ją jako <datalist> — przeglądarka podpowiada wtedy nazwy.
 * Gdy DSpace nie odpowiada, pole zostaje zwykłym polem tekstowym, a obok
 * pojawia się krótki komunikat. Nasłuch na dokumencie (focusin) obejmuje
 * też wiersze dodane przyciskiem „Dodaj kolejne”.
 */
(function () {
    "use strict";

    var stan = {}; // url → {lista: <datalist>|null, blad: string|null, czeka: [...]}

    function oznaczBlad(input, komunikat) {
        if (input.getAttribute("data-dspace-blad-pokazany")) {
            return;
        }
        input.setAttribute("data-dspace-blad-pokazany", "1");
        var info = document.createElement("span");
        info.className = "help dspace-metadatafield-status";
        info.style.marginLeft = "0.5em";
        info.textContent = komunikat;
        input.parentNode.insertBefore(info, input.nextSibling);
    }

    function podepnij(input, wpis) {
        if (wpis.lista) {
            input.setAttribute("list", wpis.lista.id);
        } else if (wpis.blad) {
            oznaczBlad(input, wpis.blad);
        }
    }

    function zaladuj(url, input) {
        var wpis = stan[url];
        if (wpis && !wpis.czeka) {
            podepnij(input, wpis);
            return;
        }
        if (wpis) {
            wpis.czeka.push(input);
            return;
        }
        wpis = stan[url] = { lista: null, blad: null, czeka: [input] };
        fetch(url, { credentials: "same-origin" })
            .then(function (resp) {
                return resp.json();
            })
            .then(function (data) {
                var pola = (data && data.fields) || [];
                if (data && data.error) {
                    wpis.blad = data.error;
                } else if (!pola.length) {
                    wpis.blad = "DSpace nie zwrócił żadnych pól — wpisz nazwę ręcznie.";
                } else {
                    var dl = document.createElement("datalist");
                    dl.id = "dspace-metadatafields-" + Object.keys(stan).length;
                    pola.forEach(function (nazwa) {
                        var opt = document.createElement("option");
                        opt.value = nazwa;
                        dl.appendChild(opt);
                    });
                    document.body.appendChild(dl);
                    wpis.lista = dl;
                }
            })
            .catch(function () {
                wpis.blad = "Nie udało się pobrać listy pól z DSpace — wpisz nazwę ręcznie.";
            })
            .then(function () {
                var czeka = wpis.czeka;
                wpis.czeka = null;
                czeka.forEach(function (el) {
                    podepnij(el, wpis);
                });
            });
    }

    document.addEventListener("focusin", function (ev) {
        var input = ev.target;
        if (!input || !input.classList || !input.classList.contains("dspace-metadatafield-picker")) {
            return;
        }
        var url = input.getAttribute("data-metadatafields-url");
        if (url) {
            zaladuj(url, input);
        }
    });
})();
