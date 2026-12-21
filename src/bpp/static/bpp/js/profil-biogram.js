/**
 * Edycja profilu: podgląd biogramu na żywo, podpięcie edytora TinyMCE
 * (window.bppEdytorBiogramu) i ciemny motyw edytora. Musi się wykonać przed
 * init_tinymce.js — dlatego zwykły (nie odroczony) skrypt.
 *
 * Dawniej skrypt inline w bpp/profil_edycja.html. Id pola i adres podglądu:
 * atrybuty data-* elementu #profil-biogram-konfiguracja.
 */
(function () {
    var form = document.getElementById('profil-edycja-form');
    var konf = document.getElementById('profil-biogram-konfiguracja');
    if (!konf) {
        return;
    }
    var biogram = document.getElementById(konf.dataset.poleBiogramu);
    var podglad = document.getElementById('biogram-podglad');
    if (!form || !biogram || !podglad) {
        return;
    }
    var tokenInput = form.querySelector('input[name=csrfmiddlewaretoken]');
    var token = tokenInput ? tokenInput.value : '';
    var timer = null;

    function odswiezPodglad() {
        var dane = new FormData();
        dane.append('biogram', biogram.value);
        fetch(konf.dataset.urlPodgladu, {
            method: 'POST',
            headers: {'X-CSRFToken': token},
            body: dane
        })
            .then(function (r) { return r.json(); })
            // xss-ok: podgląd z renderuj_biogram (nh3, safe_biogram_html)
            .then(function (d) { podglad.innerHTML = d.html; })
            .catch(function () { /* podgląd jest opcjonalny */ });
    }

    function zaplanujPodglad() {
        if (timer) {
            window.clearTimeout(timer);
        }
        timer = window.setTimeout(odswiezPodglad, 300);
    }

    biogram.addEventListener('input', zaplanujPodglad);

    // Wołane przez TinyMCE (opcja „setup”). Edytor sam przepisuje treść do pola
    // dopiero przy wysyłaniu formularza, a podgląd na żywo czyta pole.
    window.bppEdytorBiogramu = function (edytor) {
        edytor.on('input change undo redo', function () {
            edytor.save();
            biogram.dispatchEvent(new Event('input', {bubbles: true}));
        });
    };
    // Motyw z trybem ciemnym: edytor też ciemny (konfigurację czyta
    // init_tinymce.js po wczytaniu strony).
    if (getComputedStyle(document.documentElement).colorScheme === 'dark') {
        var konfiguracja = JSON.parse(biogram.dataset.mceConf);
        konfiguracja.skin = 'oxide-dark';
        konfiguracja.content_css = 'dark';
        biogram.dataset.mceConf = JSON.stringify(konfiguracja);
    }
    odswiezPodglad();
})();
