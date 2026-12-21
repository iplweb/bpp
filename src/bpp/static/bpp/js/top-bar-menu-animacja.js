/**
 * Menu górne na telefonie (akordeon, top_bar.scss do 639 px; także pasek
 * zwinięty przez top-bar-zwijanie.js): animacja
 * rozwijania i zwijania — całego menu (ikona „Menu”) i podmenu pozycji.
 *
 * Stanem dalej sterują Foundation i top-bar-menu.js (styl `display` menu,
 * klasa `is-active` pozycji); ten skrypt tylko patrzy na zmiany i dokłada
 * animację wysokości (Web Animations API). Zwijanie musi być widoczne, więc
 * na czas animacji element zostaje pokazany:
 *  - podmenu — klasa `bpp-zwijanie` na pozycji (top_bar.scss trzyma je
 *    wtedy w `display: block`),
 *  - całe menu — skrypt na chwilę cofa `display: none` wpisane przez
 *    Foundation i ustawia je z powrotem po animacji.
 *
 * Przy `prefers-reduced-motion: reduce` i na szerszych ekranach nic się
 * nie animuje — menu działa jak bez tego skryptu.
 */
(function () {
  "use strict";

  var CZAS_MS = 250;
  var WYGASZANIE = "cubic-bezier(0.215, 0.61, 0.355, 1)"; // ease-out
  // Kolejne pozycje podmenu wjeżdżają z lekkim opóźnieniem względem
  // poprzednich (najwyżej MAKS_OPOZNIENIE_MS łącznie).
  var KROK_OPOZNIENIA_MS = 15;
  var MAKS_OPOZNIENIE_MS = 90;

  // Ta sama granica co w top_bar.scss i top-bar-menu.js.
  var AKORDEON = window.matchMedia("screen and (max-width: 639px)");
  var MNIEJ_RUCHU = window.matchMedia("(prefers-reduced-motion: reduce)");

  // Właściwości „pudełka”, które przy zwiniętym elemencie mają być zerowe —
  // inaczej z wysokości 0 zostałby pasek z paddingu i ramki.
  var WYMIARY = [
    "height",
    "paddingTop",
    "paddingBottom",
    "borderTopWidth",
    "borderBottomWidth",
    "marginBottom",
  ];

  // Akordeon: telefon albo pasek zwinięty przez top-bar-zwijanie.js.
  function akordeon() {
    return (
      AKORDEON.matches ||
      document.documentElement.classList.contains("bpp-menu-zwiniete")
    );
  }

  function animowac() {
    return (
      akordeon() &&
      !MNIEJ_RUCHU.matches &&
      // Zamykanie menu po powrocie „Wstecz” (top-bar-menu.js) — bez animacji.
      !document.documentElement.classList.contains("bpp-menu-bez-animacji")
    );
  }

  function podmenu(li) {
    return li.querySelector(
      ":scope > .menu.vertical, :scope > .menu-columns-wrapper",
    );
  }

  /** Bieżące (także w trakcie animacji) wymiary elementu, w px. */
  function wymiary(el) {
    var s = getComputedStyle(el);
    var w = {};
    WYMIARY.forEach(function (k) {
      w[k] = k === "height" ? el.getBoundingClientRect().height + "px" : s[k];
    });
    return w;
  }

  function zero() {
    var w = {};
    WYMIARY.forEach(function (k) {
      w[k] = "0px";
    });
    return w;
  }

  /**
   * Pozycje, które przy rozwijaniu wysuwają się kolejno, a przy zwijaniu
   * gasną: w podmenu jego pozycje (także w kolumnach bloku
   * wielokolumnowego), w całym menu — pozycje pierwszego poziomu.
   */
  function elementy(el) {
    return Array.prototype.slice.call(
      el.querySelectorAll(
        el.id === "example-menu"
          ? ".dropdown.menu > li"
          : ":scope > li, :scope > ul > li",
      ),
    );
  }

  function zatrzymajElementy(el) {
    elementy(el).forEach(function (e) {
      e.getAnimations().forEach(function (a) {
        a.cancel();
      });
    });
  }

  function animujElementy(el, rozwijanie) {
    elementy(el).forEach(function (e, nr) {
      var ukryty = { opacity: 0, transform: "translateY(-6px)" };
      var widoczny = { opacity: 1, transform: "none" };
      e.animate(rozwijanie ? [ukryty, widoczny] : [widoczny, ukryty], {
        duration: rozwijanie ? CZAS_MS : CZAS_MS * 0.6,
        delay: rozwijanie
          ? Math.min(nr * KROK_OPOZNIENIA_MS, MAKS_OPOZNIENIE_MS)
          : 0,
        easing: WYGASZANIE,
        fill: "backwards",
      });
    });
  }

  var animacje = new WeakMap();

  /**
   * Animuje wysokość elementu od bieżącej do pełnej (rozwijanie) albo do
   * zera (zwijanie). Przerwana w połowie animacja zaczyna kolejną od
   * miejsca, w którym była — bez skoku.
   */
  function animujWysokosc(el, rozwijanie, poKoncu) {
    var trwa = animacje.get(el);
    var od = trwa ? wymiary(el) : null;
    if (trwa) {
      trwa.onfinish = null;
      trwa.cancel();
      zatrzymajElementy(el);
    }
    var pelne = wymiary(el);
    if (!od) {
      od = rozwijanie ? zero() : pelne;
    }
    var anim = el.animate([od, rozwijanie ? pelne : zero()], {
      duration: CZAS_MS,
      easing: WYGASZANIE,
    });
    animacje.set(el, anim);
    anim.onfinish = function () {
      animacje.delete(el);
      if (poKoncu) {
        poKoncu();
      }
    };
    if (!trwa) {
      animujElementy(el, rozwijanie);
    }
  }

  // --- Podmenu pozycji -------------------------------------------------

  function zwin(li, sub) {
    li.classList.add("bpp-zwijanie");
    animujWysokosc(sub, false, function () {
      li.classList.remove("bpp-zwijanie");
    });
  }

  function rozwin(li, sub) {
    li.classList.remove("bpp-zwijanie");
    animujWysokosc(sub, true);
  }

  function zatrzymaj(el) {
    var trwa = animacje.get(el);
    if (trwa) {
      trwa.finish();
    }
  }

  function obserwujPozycje(pozycje) {
    // Obserwator działa jako mikrozadanie — po zmianie klasy, ale przed
    // narysowaniem klatki, więc zwijane podmenu nie mignie zniknięciem.
    var obserwator = new MutationObserver(function (zmiany) {
      zmiany.forEach(function (z) {
        var li = z.target;
        var sub = podmenu(li);
        var bylo = /(^|\s)is-active(\s|$)/.test(z.oldValue || "");
        var jest = li.classList.contains("is-active");
        if (!sub || bylo === jest) {
          return;
        }
        if (!animowac()) {
          zatrzymaj(sub);
          return;
        }
        if (jest) {
          rozwin(li, sub);
        } else {
          zwin(li, sub);
        }
      });
    });
    pozycje.forEach(function (li) {
      obserwator.observe(li, {
        attributes: true,
        attributeFilter: ["class"],
        attributeOldValue: true,
      });
    });
  }

  // --- Całe menu (ikona „Menu”) ----------------------------------------

  function obserwujMenu(menu) {
    var zwijanie = false;

    function ustawIkone(otwarte) {
      document
        .querySelectorAll("[data-responsive-toggle] .bpp-ikona-menu")
        .forEach(function (b) {
          b.setAttribute("aria-expanded", String(otwarte));
        });
    }

    function poPrzelaczeniu() {
      if (!animowac()) {
        zatrzymaj(menu);
        return;
      }
      var ukryte = menu.style.display === "none";
      if (ukryte && zwijanie) {
        // Stuknięcie w trakcie zwijania: Foundation uznało menu za
        // widoczne i schowało je jeszcze raz — a chodziło o otwarcie.
        ukryte = false;
      }
      if (!ukryte) {
        zwijanie = false;
        menu.classList.add("bpp-animacja");
        menu.style.display = "";
        ustawIkone(true);
        animujWysokosc(menu, true, function () {
          menu.classList.remove("bpp-animacja");
        });
        return;
      }
      // Zwijanie: pokaż menu na czas animacji.
      zwijanie = true;
      menu.classList.add("bpp-animacja");
      menu.style.display = "";
      animujWysokosc(menu, false, function () {
        zwijanie = false;
        menu.classList.remove("bpp-animacja");
        // Okno w międzyczasie poszerzone: Foundation pokazało menu jako
        // pasek — nie chowaj go.
        if (akordeon()) {
          menu.style.display = "none";
        }
      });
    }

    window.jQuery(document).on(
      "toggled.zf.responsiveToggle",
      "[data-responsive-toggle]",
      function () {
        // Po pozostałych obsługach tego zdarzenia (aria-expanded ikony
        // w event-handlers.js liczy widoczność menu), ale przed
        // narysowaniem klatki.
        queueMicrotask(poPrzelaczeniu);
      },
    );

    AKORDEON.addEventListener("change", function () {
      zatrzymaj(menu);
    });
    document.addEventListener("bpp:menu-zwiniete", function () {
      zatrzymaj(menu);
    });
  }

  function init() {
    var menu = document.getElementById("example-menu");
    if (!menu || typeof menu.animate !== "function") {
      return;
    }
    obserwujPozycje(
      Array.prototype.filter.call(
        menu.querySelectorAll(".dropdown.menu > li"),
        function (li) {
          return !!podmenu(li);
        },
      ),
    );
    if (window.jQuery) {
      obserwujMenu(menu);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
