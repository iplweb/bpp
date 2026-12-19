/**
 * Wyróżnione publikacje w profilu autora: dodawanie (Select2), usuwanie
 * i zmiana kolejności z zapisem na serwerze.
 *
 * Dawniej skrypt inline w bpp/profil_wybrane_publikacje.html. Adres akcji
 * i id pola „dodaj”: atrybuty data-* elementu #wpa-konfiguracja.
 */
(function () {
    var konf = document.getElementById('wpa-konfiguracja');
    if (!konf) {
        return;
    }
    var URL_AKCJA = konf.dataset.urlAkcja;

    var lista = document.getElementById('wpa-lista');
    var pusta = document.getElementById('wpa-pusta');
    var szablon = document.getElementById('wpa-szablon-wiersza');
    var tokenInput = document.querySelector('input[name=csrfmiddlewaretoken]');
    var token = tokenInput ? tokenInput.value : '';
    if (!lista || !szablon) {
        return;
    }

    function naglowki() {
        return {'X-CSRFToken': token};
    }

    // Wyślij akcję na serwer; dane jako FormData (akcja + pola).
    function wyslij(dane) {
        return fetch(URL_AKCJA, {
            method: 'POST',
            headers: naglowki(),
            body: dane
        }).then(function (r) {
            return r.json().then(function (j) {
                return {ok: r.ok, status: r.status, json: j};
            });
        });
    }

    function odswiezPusta() {
        if (!pusta) {
            return;
        }
        pusta.hidden = lista.children.length > 0;
    }

    // Zbierz aktualną kolejność PK i utrwal ją na serwerze.
    function zapiszKolejnosc() {
        var dane = new FormData();
        dane.append('akcja', 'przesun');
        Array.prototype.forEach.call(lista.children, function (li) {
            dane.append('kolejnosc', li.getAttribute('data-pk'));
        });
        wyslij(dane);
    }

    function podepnijPrzyciski(li) {
        var usun = li.querySelector('.wpa-usun');
        usun.addEventListener('click', function () {
            usun.disabled = true;
            var pk = li.getAttribute('data-pk');
            var dane = new FormData();
            dane.append('akcja', 'usun');
            dane.append('pk', pk);
            wyslij(dane).then(function (wynik) {
                if (wynik.ok) {
                    li.parentNode.removeChild(li);
                    odswiezPusta();
                }
            }).finally(function () {
                usun.disabled = false;
            });
        });
        li.querySelector('.wpa-gora').addEventListener('click', function () {
            var poprz = li.previousElementSibling;
            if (poprz) {
                lista.insertBefore(li, poprz);
                zapiszKolejnosc();
            }
        });
        li.querySelector('.wpa-dol').addEventListener('click', function () {
            var nast = li.nextElementSibling;
            if (nast) {
                lista.insertBefore(nast, li);
                zapiszKolejnosc();
            }
        });
    }

    // Podepnij istniejące wiersze (wyrenderowane serwerowo).
    Array.prototype.forEach.call(lista.children, podepnijPrzyciski);

    function dodajWiersz(pk, opis) {
        var li = szablon.content.firstElementChild.cloneNode(true);
        li.setAttribute('data-pk', pk);
        li.querySelector('.wpa-opis').textContent = opis;
        lista.appendChild(li);
        podepnijPrzyciski(li);
        odswiezPusta();
    }

    function dodajPrace(id, opis) {
        var dane = new FormData();
        dane.append('akcja', 'dodaj');
        dane.append('rekord', id);
        return wyslij(dane).then(function (wynik) {
            if (wynik.ok && wynik.json.ok && !wynik.json.duplikat) {
                dodajWiersz(wynik.json.pk, opis);
            }
        });
    }

    // Pole „dodaj" to Select2 (DAL ListSelect2) — spójne z resztą serwisu.
    // Po wyborze pracy dodajemy ją i czyścimy pole, gotowe na kolejny wybór.
    // Select2 jest wpięty przez jQuery, więc używamy django.jQuery.
    var jq = window.django && window.django.jQuery;
    if (jq) {
        var $select = jq(document.getElementById(konf.dataset.poleDodaj));
        $select.on('select2:select', function (e) {
            var dane = e.params.data;
            dodajPrace(dane.id, dane.text).then(function () {
                $select.val(null).trigger('change');
            });
        });
    }
})();
