/**
 * Menu górne: zwijanie do ikony „Menu”, gdy pasek nie mieści się w jednym
 * wierszu.
 *
 * Stały próg szerokości (639 px) nie wystarcza: to, czy pozycje paska
 * zmieszczą się obok siebie, zależy od czcionki motywu, powiększenia
 * w przeglądarce, ustawień panelu dostępności, długości nazw w danym
 * języku i liczby pozycji (uprawnienia). Skrypt mierzy więc faktyczny
 * układ: gdy którakolwiek pozycja (albo przełącznik języka i pigułka po
 * prawej) spada do drugiego wiersza, menu zwija się jak na telefonie —
 * ikona „Menu” i akordeon (klasa `bpp-menu-zwiniete` na <html>; układ:
 * _tryb-telefonu.scss, top_bar.scss).
 *
 * Ikonę „Menu” i chowanie paska obsługuje Foundation ResponsiveToggle
 * (top_bar.html, `data-hide-for="medium"`). Zwinięcie podmienia mu próg na
 * nieistniejący, więc Foundation zachowuje się jak na telefonie: pokazuje
 * ikonę, chowa pasek i otwiera go po stuknięciu — z animacją
 * z top-bar-menu-animacja.js.
 *
 * Pierwszy pomiar robi top-bar-zwijanie-teraz.js zaraz po znacznikach
 * paska, przed jego narysowaniem. Potem skrypt sprawdza przy zmianie
 * szerokości okna,
 * ustawień dostępności i po wczytaniu czcionek: na chwilę (bez rysowania
 * klatki) pokazuje pasek, mierzy i decyduje. Rozwinięcie wymaga zapasu
 * LUZ_PX, żeby menu nie przeskakiwało tam i z powrotem na granicy.
 *
 * Wynik trafia do localStorage — top-bar-zwijanie-start.js ustawia klasę
 * na kolejnych stronach jeszcze przed narysowaniem paska.
 *
 * Pilnuje tego test src/integration_tests/test_top_bar_menu_zwijanie.py.
 */
(function () {
  "use strict";

  var KLASA = "bpp-menu-zwiniete";
  var KLUCZ = "bpp-menu-zwiniete";
  var PROG = "medium";
  // Nazwa progu, którego Foundation nie zna: MediaQuery.atLeast() zwraca
  // dla niej false, czyli „telefon”.
  var ZAWSZE = "bpp-menu-zwiniete";
  var LUZ_PX = 24;
  var TELEFON = window.matchMedia("screen and (max-width: 639px)");

  var html = document.documentElement;
  var przelacznik = null;
  var ostatniaSzerokosc = null;
  var zalegle = false;
  var zegar = null;

  function zwiniete() {
    return html.classList.contains(KLASA);
  }

  function menu() {
    return document.getElementById("example-menu");
  }

  function ustawFoundation() {
    if (przelacznik) {
      przelacznik.options.hideFor = zwiniete() ? ZAWSZE : PROG;
      przelacznik._update();
      if (!zwiniete() && !TELEFON.matches) {
        // jQuery.show() po wcześniejszym hide() wpisuje `display: block`,
        // a pasek jest flexem (Foundation .top-bar) — bez tego pigułka
        // spadała do drugiego wiersza i pomiar zawsze wychodził „za wąsko”.
        // Na telefonie Foundation pasek właśnie schował (`display: none`) —
        // wyczyszczenie stylu otworzyłoby menu bez stuknięcia w ikonę.
        var m = menu();
        if (m) {
          m.style.display = "";
        }
      }
    }
  }

  function powiadom() {
    document.dispatchEvent(
      new CustomEvent("bpp:menu-zwiniete", {
        detail: { zwiniete: zwiniete() },
      }),
    );
  }

  /** Pozycje pierwszego poziomu i blok po prawej — to, co ma być w wierszu. */
  function elementyWiersza(m) {
    return Array.prototype.filter.call(
      m.querySelectorAll(
        ":scope > .top-bar-left > .dropdown.menu > li," +
          ":scope > .top-bar-right > .dropdown.menu > li," +
          ":scope > .bpp-pigulka-miejsce",
      ),
      function (e) {
        var r = e.getBoundingClientRect();
        return r.width > 0 && r.height > 0;
      },
    );
  }

  function zawija(m) {
    var elementy = elementyWiersza(m);
    if (elementy.length < 2) {
      return false;
    }
    var pierwszy = elementy[0].getBoundingClientRect();
    var srodek = pierwszy.top + pierwszy.height / 2;
    return elementy.some(function (e) {
      return e.getBoundingClientRect().top > srodek;
    });
  }

  function klucz() {
    return typeof window.bppMenuZwijanieKlucz === "function"
      ? window.bppMenuZwijanieKlucz()
      : html.lang || "";
  }

  /**
   * Zapamiętaj: przy tej szerokości okna pasek się mieści albo nie.
   * `zawija` = największa szerokość, przy której się nie zmieścił.
   */
  function zapamietaj(szerokosc, nieMiesci) {
    var pomiary;
    try {
      pomiary = JSON.parse(window.localStorage.getItem(KLUCZ) || "null");
    } catch (e) {
      if (!(e instanceof DOMException || e instanceof SyntaxError)) {
        throw e;
      }
      pomiary = null; // localStorage zablokowany albo zepsuty wpis
    }
    pomiary = pomiary && typeof pomiary === "object" ? pomiary : {};
    var wpis = pomiary[klucz()] || {};
    if (nieMiesci) {
      wpis.zawija = Math.max(wpis.zawija || 0, szerokosc);
    } else if (typeof wpis.zawija === "number" && wpis.zawija >= szerokosc) {
      delete wpis.zawija;
    }
    pomiary[klucz()] = wpis;
    try {
      window.localStorage.setItem(KLUCZ, JSON.stringify(pomiary));
    } catch (e) {
      if (!(e instanceof DOMException)) {
        throw e;
      }
      // localStorage zablokowany albo pełny — bez zapamiętywania.
    }
  }

  function sprawdz() {
    var m = menu();
    if (!m) {
      return;
    }
    if (TELEFON.matches) {
      // Telefon: akordeon i tak z CSS-a, zwinięcie niepotrzebne.
      if (zwiniete()) {
        html.classList.remove(KLASA);
        ustawFoundation();
        powiadom();
      }
      return;
    }
    var bylo = zwiniete();
    // Otwarte zwinięte menu = Foundation zdjęło mu `display: none`. Przed
    // inicjalizacją Foundation (wczesny pomiar) menu ukrywa CSS z bare.html.
    if (bylo && przelacznik && m.style.display !== "none") {
      // Akordeon otwarty — nie zamykaj go pod palcem, sprawdź po zamknięciu.
      zalegle = true;
      return;
    }
    zalegle = false;
    ostatniaSzerokosc = window.innerWidth;

    // Pomiar na pasku w zwykłym układzie. Wszystko poniżej dzieje się
    // w jednym zadaniu, więc przeglądarka nie narysuje stanu pośredniego.
    if (bylo) {
      html.classList.remove(KLASA);
      ustawFoundation();
      m.style.paddingRight =
        parseFloat(getComputedStyle(m).paddingRight) + LUZ_PX + "px";
    }
    var nieMiesci = zawija(m);
    m.style.paddingRight = "";
    zapamietaj(window.innerWidth, nieMiesci);

    if (nieMiesci) {
      html.classList.add(KLASA);
      ustawFoundation();
    }
    if (nieMiesci !== bylo) {
      powiadom();
    }
  }

  // Na następną klatkę (ResizeObserver — zmiana układu w jego wywołaniu
  // dałaby błąd „ResizeObserver loop”).
  function zaplanuj() {
    cancelAnimationFrame(zegar);
    zegar = requestAnimationFrame(sprawdz);
  }

  function nasluchuj() {
    // Od razu, nie z opóźnieniem: zdarzenie resize przychodzi przed
    // narysowaniem klatki, więc zawinięty pasek nie zdąży się pokazać.
    window.addEventListener("resize", function () {
      if (window.innerWidth !== ostatniaSzerokosc) {
        sprawdz();
      }
    });

    // Ustawienia panelu dostępności (atrybuty data-dostepnosc-* na <html>).
    new MutationObserver(function (zmiany) {
      if (
        zmiany.some(function (z) {
          return z.attributeName.indexOf("data-dostepnosc-") === 0;
        })
      ) {
        sprawdz();
      }
    }).observe(html, { attributes: true });

    // Czcionki z motywu wczytane później niż pierwszy pomiar.
    if (document.fonts) {
      document.fonts.ready.then(sprawdz);
      document.fonts.addEventListener("loadingdone", sprawdz);
    }

    // Pasek rozwinięty: zmiana jego wysokości (np. pozycja spadła do
    // drugiego wiersza) też wymaga sprawdzenia.
    var lista = document.querySelector("#example-menu > .top-bar-left");
    if (lista && typeof ResizeObserver === "function") {
      new ResizeObserver(function () {
        if (!zwiniete()) {
          zaplanuj();
        }
      }).observe(lista);
    }

    // Akordeon zamknięty po zmianie szerokości okna — sprawdź teraz
    // (po animacji zwijania z top-bar-menu-animacja.js).
    window
      .jQuery(document)
      .on("toggled.zf.responsiveToggle", "[data-responsive-toggle]", function () {
        if (zalegle) {
          setTimeout(sprawdz, 300);
        }
      });
  }

  // Wczesny pomiar: top-bar-zwijanie-teraz.js tuż po znacznikach paska
  // (top_bar.html), zanim przeglądarka go narysuje — także przy pierwszej
  // wizycie i nowej szerokości okna, gdy przewidywanie nic nie wie.
  window.bppMenuZwijanie = { sprawdz: sprawdz };

  if (!window.jQuery) {
    return;
  }

  // Foundation zgłasza gotowy ResponsiveToggle zaraz po jego _update(),
  // jeszcze przed narysowaniem: przewidywanie z top-bar-zwijanie-start.js
  // obowiązuje od pierwszej klatki, pomiar — przed następną. Nazwa
  // zdarzenia z myślnikiem (Plugin: `init.zf.<nazwa-wtyczki>`), inaczej niż
  // `toggled.zf.responsiveToggle`.
  window
    .jQuery(document)
    .on("init.zf.responsive-toggle", "[data-responsive-toggle]", function () {
      if (przelacznik) {
        return;
      }
      przelacznik = window.jQuery(this).data("zfPlugin") || null;
      if (!przelacznik) {
        return;
      }
      if (zwiniete()) {
        ustawFoundation();
      }
      nasluchuj();
      requestAnimationFrame(sprawdz);
    });
})();
