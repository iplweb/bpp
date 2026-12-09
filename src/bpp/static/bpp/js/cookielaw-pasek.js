/*
 * Pasek zgody na ciasteczka (templates/cookielaw/rejectable.html):
 * odnośnik do ustawień ciasteczek TEJ przeglądarki, odstęp pod paskiem
 * i obiekt Cookielaw (zgoda / odmowa). Przyciski paska mają
 * data-cookielaw="accept|reject" zamiast onclick.
 */
(function() {
    // Podpowiedz kierujemy do ustawien TEJ przegladarki — pelna lista
    // czterech linkow w pasku bylaby dluzsza niz sam komunikat.
    function wykryjPrzegladarke() {
        var ua = navigator.userAgent.toLowerCase();

        // Kolejnosc ma znaczenie: Edge i Opera podaja sie tez za Chrome,
        // wiec musza byc sprawdzone przed nim.
        if (ua.indexOf('edg') !== -1) { return 'edge'; }
        if (ua.indexOf('opr') !== -1 || ua.indexOf('opera') !== -1) { return 'opera'; }
        if (ua.indexOf('firefox') !== -1) { return 'firefox'; }
        if (ua.indexOf('chrome') !== -1) { return 'chrome'; }
        if (ua.indexOf('safari') !== -1) { return 'safari'; }
        return null;
    }

    var LINKI = {
        chrome: {
            url: 'https://support.google.com/chrome/answer/95647',
            tekst: 'Ustawienia ciasteczek w Chrome'
        },
        firefox: {
            url: 'https://support.mozilla.org/pl/kb/usuwanie-ciasteczek-i-danych-stron-firefox',
            tekst: 'Ustawienia ciasteczek w Firefoksie'
        },
        edge: {
            // Adres kanoniczny (poprzedni, z polskimi znakami w sciezce,
            // dzialal tylko przez przekierowanie).
            url: 'https://support.microsoft.com/pl-PL/edge/manage-cookies-in-microsoft-edge-view-allow-block-delete-and-use',
            tekst: 'Ustawienia ciasteczek w Edge'
        },
        opera: {
            url: 'https://help.opera.com/pl/latest/web-preferences/',
            tekst: 'Ustawienia ciasteczek w Operze'
        },
        safari: {
            url: 'https://support.apple.com/pl-pl/105082',
            tekst: 'Ustawienia ciasteczek w Safari'
        }
    };

    var kontener = document.getElementById('browser-specific-links');
    if (!kontener) { return; }

    var nazwa = wykryjPrzegladarke();
    var link = nazwa ? LINKI[nazwa] : null;

    if (link) {
        var a = document.createElement('a');
        a.href = link.url;
        a.target = '_blank';
        a.rel = 'noopener';
        a.textContent = link.tekst;

        // Ta sama ikona odnosnika zewnetrznego co przy NASK. Klonujemy
        // ja z gotowego elementu w szablonie zamiast sklejac druga kopie
        // sciezek SVG — jedno zrodlo ksztaltu, zero rozjazdu.
        var wzor = document.querySelector('.ikona-zewnetrzna');
        if (wzor) {
            a.appendChild(wzor.cloneNode(true));
        }

        var dlaCzytnika = document.createElement('span');
        dlaCzytnika.className = 'show-for-sr';
        dlaCzytnika.textContent = 'Otwiera się w nowej karcie';
        a.appendChild(dlaCzytnika);

        kontener.appendChild(a);

        var sep = document.createElement('span');
        sep.className = 'cookie-pasek__sep';
        sep.setAttribute('aria-hidden', 'true');
        sep.textContent = '·';
        kontener.appendChild(sep);
    }
})();

// Pasek jest `position: fixed`, wiec nie zajmuje miejsca w przeplywie —
// bez rezerwacji przykrywalby dol strony na stale i nie dalo by sie
// przewinac do stopki. Odstep liczymy z realnej wysokosci paska, bo ta
// zalezy od dlugosci tekstu, szerokosci okna i ustawien czcionki
// uzytkownika; stala wartosc rozjezdzalaby sie przy kazdej z tych zmian.
(function() {
    var pasek = document.getElementById('CookielawBanner');
    if (!pasek) { return; }

    function dopasujOdstep() {
        var wysokosc = pasek.offsetHeight;
        document.body.style.paddingBottom = wysokosc + 'px';
        // Ten sam zapas dla przewijania do elementu z focusem
        // (WCAG 2.4.11 Focus Not Obscured).
        document.documentElement.style.scrollPaddingBottom = wysokosc + 'px';
    }

    dopasujOdstep();

    // Zawijanie tekstu zmienia wysokosc paska przy zmianie szerokosci
    // okna i przy zmianie rozmiaru czcionki w przegladarce.
    if (typeof ResizeObserver === 'function') {
        new ResizeObserver(dopasujOdstep).observe(pasek);
    } else {
        window.addEventListener('resize', dopasujOdstep);
    }
})();

window.Cookielaw = {
    accept: function() {
        document.cookie = 'cookielaw_accepted=1; max-age=31536000; path=/; SameSite=Lax';
        document.getElementById('CookielawBanner').style.display = 'none';
        document.body.style.paddingBottom = '';
        document.documentElement.style.scrollPaddingBottom = '';
        window.location.reload();
    },

    reject: function() {
        document.cookie = 'cookielaw_accepted=0; max-age=31536000; path=/; SameSite=Lax';
        document.getElementById('CookielawBanner').style.display = 'none';
        document.body.style.paddingBottom = '';
        document.documentElement.style.scrollPaddingBottom = '';
        window.location.reload();
    }
};

document.addEventListener("click", function (e) {
    var przycisk = e.target.closest("[data-cookielaw]");
    if (!przycisk || !window.Cookielaw) return;
    if (przycisk.getAttribute("data-cookielaw") === "accept") {
        window.Cookielaw.accept();
    } else {
        window.Cookielaw.reject();
    }
});
