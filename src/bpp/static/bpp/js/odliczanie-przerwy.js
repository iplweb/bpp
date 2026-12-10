/*
 * Odliczanie w banerze przerwy technicznej (django_countdown/countdown_banner.html,
 * szablon nadpisany w BPP). Logika jak w skrypcie inline pakietu
 * django-countdown 0.4.0, przeniesiona do pliku pod ostrą CSP.
 * Etykiety: atrybuty data-* tego <script>; czasy: data-target-time liczników.
 */
(function () {
    var skrypt = document.currentScript;
    if (!skrypt) { return; }
    var e = skrypt.dataset;

    if (document.getElementById('grp-header')) {
        document.body.classList.add('has-countdown-banner');
    }

    function formatuj(odstep) {
        var dni = Math.floor(odstep / (1000 * 60 * 60 * 24));
        var godz = Math.floor((odstep % (1000 * 60 * 60 * 24)) / (1000 * 60 * 60));
        var min = Math.floor((odstep % (1000 * 60 * 60)) / (1000 * 60));
        var sek = Math.floor((odstep % (1000 * 60)) / 1000);
        var czesci = [];
        if (dni > 0) { czesci.push(dni + " " + e.dni); }
        if (godz > 0) { czesci.push(godz + " " + e.godz); }
        if (min > 0) { czesci.push(min + " " + e.min); }
        if (sek >= 0) { czesci.push(sek + " " + e.sek); }
        return czesci.join(" ");
    }

    function odliczaj(licznik, poKoncu, przedrostek) {
        if (!licznik) { return; }
        var cel = new Date(licznik.dataset.targetTime).getTime();
        var interwal = null;

        function tik() {
            var odstep = cel - new Date().getTime();
            if (odstep < 0) {
                licznik.textContent = poKoncu;
                if (interwal) { clearInterval(interwal); }
                setTimeout(function () { window.location.reload(); }, 3000);
                return;
            }
            licznik.textContent = przedrostek + formatuj(odstep);
        }

        tik();
        interwal = setInterval(tik, 1000);
    }

    // Przed przerwą: licznik do zablokowania serwisu (widzą wszyscy).
    odliczaj(document.getElementById('countdown-timer'), e.przerwaTrwa, "");
    // W trakcie przerwy: licznik do jej końca (tylko superużytkownik).
    odliczaj(
        document.getElementById('maintenance-timer'),
        e.przerwaSkonczona,
        e.konczySie + " "
    );
})();
