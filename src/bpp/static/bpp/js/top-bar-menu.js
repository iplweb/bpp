/**
 * Menu górne strony publicznej (top_bar.html): mysz i dotyk.
 *
 * Podmenu są dwojakie:
 *  - zwykłe listy (`li > ul.menu.vertical`) — obsługuje je Foundation
 *    DropdownMenu (klasa `is-active`), także na dotyku;
 *  - bloki wielokolumnowe (`li.has-submenu > .menu-columns-wrapper`) —
 *    Foundation ich NIE widzi (podmenu to <div>, nie <ul>), więc otwierał
 *    je wyłącznie `:hover` i skrypt na `mouseenter`.
 *
 * FD#626: na telefonie nie ma najechania kursorem — jest tylko to, co
 * przeglądarka „dorobi” po stuknięciu, a to bywa różne (iOS potrafi nie
 * wysłać kliknięcia albo nie zdjąć `:hover`). Dlatego dotyk ma tu własną,
 * jawną ścieżkę: stuknięcie pozycji przełącza klasę `is-active`, stuknięcie
 * poza menu ją zdejmuje, a zdarzenia myszy „dorobione” po dotyku są
 * ignorowane. Ścieżka myszy (pokazanie od razu, chowanie z opóźnieniem)
 * działa jak dotąd.
 *
 * Telefon (do 639 px, top_bar.scss) i pasek, który nie mieści się
 * w jednym wierszu (top-bar-zwijanie.js): menu jest akordeonem — podmenu
 * rozwija się pod swoją pozycją, a nie nad treścią strony. Pozycje
 * przełącza wtedy dopiero kliknięcie (stuknięcie bez przesunięcia palca),
 * nie `touchstart`: menu przewija się w środku, a przewijanie zaczęte na
 * pozycji nie może jej rozwijać ani zwijać. Ścieżka myszy jest tam
 * wyłączona — najechanie nie rozwija akordeonu.
 *
 * Pilnuje tego test src/integration_tests/test_top_bar_menu_dotyk.py.
 */
(function () {
  "use strict";

  // Mysz: podmenu chowa się dopiero po chwili od zjechania kursorem.
  var CZAS_ZAMYKANIA_MS = 500;
  // Tyle po dotyku zdarzenia myszy uznajemy za „dorobione” przez
  // przeglądarkę (mouseenter/mouseleave/click po stuknięciu), a nie za
  // prawdziwy ruch kursora.
  var OKNO_DOTYKU_MS = 1000;
  // Odstęp otwartego podmenu od dolnej krawędzi ekranu (dotyk).
  var MARGINES_DOLNY_PX = 12;
  var MIN_WYSOKOSC_PODMENU_PX = 160;

  var STYLE_MYSZY = [
    "visibility",
    "opacity",
    "max-height",
    "transform",
    "pointer-events",
  ];

  var ostatniDotyk = 0;
  var zegary = new WeakMap();

  // Ta sama granica co w top_bar.scss (akordeon na telefonie). Akordeon
  // jest też na szerszym ekranie, gdy pasek nie mieści się w jednym
  // wierszu (klasa z top-bar-zwijanie.js).
  var AKORDEON = window.matchMedia("screen and (max-width: 639px)");

  function trybAkordeonu() {
    return (
      AKORDEON.matches ||
      document.documentElement.classList.contains("bpp-menu-zwiniete")
    );
  }

  function dotykPrzedChwila() {
    return Date.now() - ostatniDotyk < OKNO_DOTYKU_MS;
  }

  function podmenu(li) {
    return li.querySelector(
      ":scope > .menu.vertical, :scope > .menu-columns-wrapper",
    );
  }

  function anulujZamykanie(li) {
    var zegar = zegary.get(li);
    if (zegar) {
      clearTimeout(zegar);
      zegary.delete(li);
    }
  }

  /**
   * Zdejmuje fokus z pola formularza poza menu, gdy podmenu się otwiera.
   * Rozszerzenia z hasłami (np. Bitwarden) pokazują przy polu własne okienko
   * podpowiedzi w warstwie nad całą stroną — żaden z-index go nie przykryje,
   * więc zasłaniałoby nasze podmenu. Chowają je, gdy pole traci fokus.
   */
  function zwolnijPoleFormularza() {
    var pole = document.activeElement;
    if (
      pole &&
      pole.matches &&
      pole.matches("input, textarea, select") &&
      !pole.closest(".top-bar")
    ) {
      pole.blur();
    }
  }

  function pokazMysza(sub) {
    sub.style.visibility = "visible";
    sub.style.opacity = "1";
    sub.style.maxHeight = "800px";
    sub.style.transform = "translateY(0) scaleY(1)";
    // Jawnie, nie przez :hover z arkusza: ten działa tylko przy
    // `(hover: hover)`, a mysz bywa też podpięta do tabletu.
    sub.style.pointerEvents = "auto";
  }

  function schowajMysza(sub) {
    sub.style.visibility = "hidden";
    sub.style.opacity = "0";
    sub.style.maxHeight = "0";
    sub.style.transform = "translateY(-20px) scaleY(0.8)";
    sub.style.removeProperty("pointer-events");
  }

  /**
   * Zdejmuje style wpisane przez ścieżkę myszy. Inaczej `visibility:
   * hidden` w atrybucie style wygrywa z klasą `is-active` i podmenu
   * otwarte dotykiem pozostaje niewidoczne.
   */
  function wyczyscStyleMyszy(sub) {
    STYLE_MYSZY.forEach(function (nazwa) {
      sub.style.removeProperty(nazwa);
    });
  }

  // Odstęp bloku wielokolumnowego od krawędzi okna, gdy trzeba go przesunąć.
  var MARGINES_BOCZNY_PX = 8;

  /**
   * Blok wielokolumnowy otwiera się wyśrodkowany pod swoją pozycją, a gdy
   * wystawałby poza okno — dosunięty do jego krawędzi. Na telefonie (i gdy
   * menu jest zwinięte, top-bar-zwijanie.js) zajmuje całą szerokość
   * (top_bar.scss), więc tam te ustawienia nie mają znaczenia.
   */
  function ustawStrone(li, sub) {
    li.classList.remove("opens-left");
    sub.style.left = "";
    sub.style.right = "";

    // Szerokość okna mierzymy ZANIM blok trafi do układu i nie z samego
    // window.innerWidth: na telefonie i tablecie blok wystający poza ekran
    // poszerza obszar układu strony, więc innerWidth rośnie razem z nim
    // i blok „mieścił się” zawsze — stąd ucięta „ewaluacja” w telefonie
    // poziomo i na tablecie pionowo.
    var szerokoscOkna = Math.min(
      window.innerWidth,
      document.documentElement.clientWidth,
    );

    // Na czas pomiaru: w układzie, ale niewidoczne.
    var widocznosc = sub.style.visibility;
    var wyswietlanie = sub.style.display;
    sub.style.visibility = "hidden";
    sub.style.display = "flex";

    var szerokosc = sub.getBoundingClientRect().width;
    var liRect = li.getBoundingClientRect();

    sub.style.visibility = widocznosc;
    sub.style.display = wyswietlanie;

    // Blok wyśrodkowany pod swoją pozycją — do każdej kolumny kursor ma
    // blisko — i dosunięty do krawędzi okna, gdy by poza nie wystawał.
    // Wcześniej blok przylegał lewą albo prawą krawędzią do pozycji, więc
    // szerokie menu („integracje”) otwierało się daleko w bok, a po drugiej
    // stronie zostawało wolne miejsce.
    var lewaKrawedz = liRect.left + liRect.width / 2 - szerokosc / 2;
    lewaKrawedz = Math.min(
      lewaKrawedz,
      szerokoscOkna - szerokosc - MARGINES_BOCZNY_PX,
    );
    lewaKrawedz = Math.max(lewaKrawedz, MARGINES_BOCZNY_PX);
    sub.style.left = Math.round(lewaKrawedz - liRect.left) + "px";
    sub.style.right = "auto";
  }

  /**
   * Dotyk: na szerokim ekranie pasek menu jest przyklejony do góry, więc
   * podmenu wyższe niż ekran nie dałoby się przewinąć razem ze stroną.
   * Ograniczamy jego wysokość do miejsca pod pozycją — reszta przewija się
   * w środku (top_bar.scss, `--bpp-podmenu-max`).
   */
  function ograniczWysokosc(li, sub) {
    var miejsce =
      window.innerHeight - li.getBoundingClientRect().bottom - MARGINES_DOLNY_PX;
    sub.style.setProperty(
      "--bpp-podmenu-max",
      Math.max(MIN_WYSOKOSC_PODMENU_PX, Math.round(miejsce)) + "px",
    );
  }

  /**
   * Akordeon: rozwinięte podmenu ma być widać — menu przewija się
   * w środku, więc przesuwamy je tak, żeby podmenu zmieściło się pod
   * dolną krawędzią, ale pozycja nie uciekła za górną.
   */
  function pokazWPanelu(li) {
    var panel = li.closest(".top-bar");
    if (!panel) {
      return;
    }
    var p = panel.getBoundingClientRect();
    var r = li.getBoundingClientRect();
    if (r.bottom > p.bottom) {
      panel.scrollTop += Math.min(r.bottom - p.bottom, r.top - p.top);
    }
  }

  /**
   * Akordeon: wysokość paska z ikoną menu. Pasek jest przyklejony do góry,
   * więc menu pod nim może mieć najwyżej resztę ekranu (top_bar.scss,
   * --bpp-menu-gora).
   */
  function ustawGoreMenu() {
    var pasek = document.querySelector("nav.sticky-header .title-bar");
    var wysokosc = pasek ? pasek.getBoundingClientRect().height : 0;
    if (wysokosc) {
      document.documentElement.style.setProperty(
        "--bpp-menu-gora",
        Math.round(wysokosc) + "px",
      );
    }
  }

  function init() {
    var pozycje = Array.prototype.filter.call(
      document.querySelectorAll(".top-bar .dropdown.menu > li"),
      function (li) {
        return !!podmenu(li);
      },
    );
    if (!pozycje.length) {
      return;
    }
    var wielokolumnowe = pozycje.filter(function (li) {
      return li.classList.contains("has-submenu");
    });

    function ustawOtwarte(li, otwarte) {
      if (otwarte) {
        zwolnijPoleFormularza();
      }
      li.classList.toggle("is-active", otwarte);
      var link = li.querySelector(":scope > a");
      if (link) {
        link.setAttribute("aria-expanded", String(otwarte));
      }
    }

    function zamknijWielokolumnowe(procz) {
      wielokolumnowe.forEach(function (li) {
        if (li !== procz && li.classList.contains("is-active")) {
          ustawOtwarte(li, false);
        }
      });
    }

    /**
     * Zamyka zwykłe podmenu otwarte przez Foundation — tak, jak robi to
     * jego własne `_hide()` (klasy + znacznik „otwarte kliknięciem”,
     * bez którego kolejne stuknięcie by je zamykało zamiast otwierać).
     */
    function zamknijZwykle() {
      pozycje.forEach(function (li) {
        if (li.classList.contains("has-submenu")) {
          return;
        }
        li.classList.remove("is-active");
        if (li.hasAttribute("data-is-click")) {
          li.setAttribute("data-is-click", "false");
        }
        podmenu(li).classList.remove("js-dropdown-active");
      });
    }

    function przelaczWielokolumnowe(li) {
      var otworz = !li.classList.contains("is-active");
      zamknijWielokolumnowe(li);
      if (otworz) {
        zamknijZwykle();
        if (!trybAkordeonu()) {
          var sub = podmenu(li);
          ustawStrone(li, sub);
          ograniczWysokosc(li, sub);
        }
      }
      ustawOtwarte(li, otworz);
      if (otworz && trybAkordeonu()) {
        pokazWPanelu(li);
      }
    }

    // --- Dotyk -----------------------------------------------------------

    function poDotyku(e) {
      ostatniDotyk = Date.now();
      if (e.type !== "touchstart") {
        return;
      }
      // Stan po myszy (urządzenia z myszą i ekranem dotykowym) nie może
      // przesłaniać klas ustawianych dotykiem.
      pozycje.forEach(function (li) {
        anulujZamykanie(li);
        wyczyscStyleMyszy(podmenu(li));
      });
      // Stuknięcie poza otwartym blokiem wielokolumnowym zamyka go. Zwykłe
      // podmenu zamyka w tej sytuacji samo Foundation.
      if (!e.target.closest) {
        return;
      }
      if (trybAkordeonu()) {
        // Akordeon: dotknięcie w obrębie menu (np. żeby je przewinąć)
        // nie zwija rozwiniętej pozycji — robi to dopiero stuknięcie
        // innej pozycji albo poza menu.
        if (!e.target.closest(".top-bar")) {
          zamknijWielokolumnowe(null);
        }
        return;
      }
      zamknijWielokolumnowe(
        e.target.closest(".top-bar .dropdown.menu > li.has-submenu.is-active"),
      );
    }

    document.addEventListener("touchstart", poDotyku, {
      capture: true,
      passive: true,
    });
    document.addEventListener("touchend", poDotyku, {
      capture: true,
      passive: true,
    });

    // Urządzenia z myszą i ekranem dotykowym: blok otwarty dotykiem
    // zamyka też kliknięcie myszą obok.
    document.addEventListener("mousedown", function (e) {
      if (dotykPrzedChwila()) {
        return;
      }
      zamknijWielokolumnowe(
        e.target.closest(".top-bar .dropdown.menu > li.has-submenu.is-active"),
      );
    });

    wielokolumnowe.forEach(function (li) {
      var link = li.querySelector(":scope > a");
      if (!link) {
        return;
      }
      link.setAttribute("aria-expanded", "false");

      // Tak samo jak Foundation dla zwykłych podmenu: reagujemy już na
      // touchstart i blokujemy „dorobione” zdarzenia myszy oraz kliknięcie.
      // Dzięki temu stuknięcie daje dokładnie jedno przełączenie,
      // niezależnie od tego, co przeglądarka robi po dotyku.
      link.addEventListener(
        "touchstart",
        function (e) {
          if (trybAkordeonu()) {
            // Akordeon: przełącza kliknięcie (niżej).
            return;
          }
          e.preventDefault();
          przelaczWielokolumnowe(li);
        },
        { passive: false },
      );

      link.addEventListener("click", function (e) {
        // Dalej nie puszczamy: Foundation uważa tę pozycję za zwykły link
        // i po kliknięciu zamyka wszystkie menu — także to, które właśnie
        // otwieramy.
        e.stopPropagation();
        // Klawiatura (Enter na pozycji): detail === 0. Akordeon: każde
        // kliknięcie, także stuknięcie palcem.
        if (e.detail === 0 || trybAkordeonu()) {
          przelaczWielokolumnowe(li);
        }
      });

      // Z tego samego powodu: kliknięcie w puste miejsce otwartego bloku
      // (odstęp, linia) nie może go zamykać. Kliknięcia linków idą dalej —
      // korzystają z nich handlery na dokumencie (data-action).
      podmenu(li).addEventListener("click", function (e) {
        if (!e.target.closest("a")) {
          e.stopPropagation();
        }
      });
    });

    // Pozycje z podmenu mają href="#": kliknięcie przewijało stronę na samą
    // górę i dopisywało „#” do adresu.
    pozycje.forEach(function (li) {
      var link = li.querySelector(":scope > a");
      if (link && link.getAttribute("href") === "#") {
        link.addEventListener("click", function (e) {
          e.preventDefault();
        });
      }
    });

    // Akordeon: zwykłe podmenu (Foundation) przełącza kliknięcie, nie
    // `touchstart` — Foundation reaguje na oba, więc `touchstart` na
    // pozycjach z podmenu zatrzymujemy, zanim do niego dotrze. Inaczej
    // przewijanie menu zaczęte na pozycji rozwijałoby ją (i blokowało
    // przewijanie przez preventDefault Foundation).
    var menuGlowne = document.querySelector(".top-bar .dropdown.menu");
    menuGlowne.addEventListener(
      "touchstart",
      function (e) {
        if (
          trybAkordeonu() &&
          e.target.closest &&
          e.target.closest(".dropdown.menu > li > a")
        ) {
          e.stopPropagation();
        }
      },
      { capture: true, passive: true },
    );

    // Akordeon bez ekranu dotykowego (wąskie okno z myszą albo DevTools
    // przełączone w tryb telefonu po załadowaniu strony). Foundation
    // (DropdownMenu, clickOpen: false) podpina kliknięcie pozycji z podmenu
    // tylko wtedy, gdy przeglądarka ma `ontouchstart`, a najechanie myszą
    // blokujemy w akordeonie niżej — zwykłe podmenu nie dawało się więc
    // rozwinąć wcale. Ten sam warunek co w Foundation, sprawdzany przy
    // starcie strony, tak jak tam.
    var foundationMaKlikniecie =
      "ontouchstart" in window || typeof window.ontouchstart !== "undefined";
    if (!foundationMaKlikniecie && window.jQuery) {
      pozycje.forEach(function (li) {
        var link = li.querySelector(":scope > a");
        if (li.classList.contains("has-submenu") || !link) {
          return;
        }
        link.addEventListener("click", function (e) {
          if (!trybAkordeonu()) {
            return;
          }
          var plugin = window.jQuery(menuGlowne).data("zfPlugin");
          if (!plugin) {
            return;
          }
          e.preventDefault();
          if (li.classList.contains("is-active")) {
            plugin._hide(window.jQuery(li));
          } else {
            plugin._show(window.jQuery(podmenu(li)));
          }
        });
      });
    }

    // --- Akordeon: wybór pozycji prowadzącej do strony ------------------
    // Na telefonie po stuknięciu linku menu zostaje otwarte, a wybrana
    // pozycja podświetla się z paskiem postępu (top_bar.scss,
    // `.bpp-wybrane`) aż do opuszczenia strony — widać, co się wybrało
    // i że coś się dzieje. Nawigacja rusza od razu, bez opóźniania.
    // Foundation domyślnie zamyka podmenu po kliknięciu pozycji-liścia
    // (closeOnClickInside) — dla takich kliknięć zatrzymujemy zdarzenie,
    // zanim do niego dotrze. Na komputerze (medium+) nic się nie zmienia.
    var calyPasek = document.getElementById("example-menu");

    function linkDoStrony(a, e) {
      if (
        !a ||
        e.defaultPrevented ||
        e.button !== 0 ||
        e.ctrlKey ||
        e.metaKey ||
        e.shiftKey ||
        e.altKey
      ) {
        return false;
      }
      var href = a.getAttribute("href");
      return !(
        !href ||
        href.charAt(0) === "#" ||
        /^javascript:/i.test(href) ||
        a.hasAttribute("target") ||
        a.hasAttribute("download") ||
        a.hasAttribute("data-action") ||
        a.hasAttribute("aria-haspopup") ||
        a.hasAttribute("data-toggle")
      );
    }

    function zdejmijWybor() {
      calyPasek.querySelectorAll(".bpp-wybrane").forEach(function (li) {
        li.classList.remove("bpp-wybrane");
        var a = li.querySelector(":scope > a");
        if (a) {
          a.removeAttribute("aria-busy");
        }
      });
    }

    if (calyPasek) {
      calyPasek.addEventListener(
        "click",
        function (e) {
          if (!trybAkordeonu() || !e.target.closest) {
            return;
          }
          var a = e.target.closest(".dropdown.menu a");
          if (!linkDoStrony(a, e)) {
            return;
          }
          e.stopPropagation();
          zdejmijWybor();
          a.closest("li").classList.add("bpp-wybrane");
          a.setAttribute("aria-busy", "true");
        },
        true,
      );

      // Powrót przyciskiem „Wstecz” z pamięci podręcznej przeglądarki
      // (bfcache): strona wraca w stanie sprzed przejścia — zdejmij wybór
      // i zamknij menu, bez animacji (top-bar-menu-animacja.js).
      window.addEventListener("pageshow", function (e) {
        if (!e.persisted) {
          return;
        }
        var html = document.documentElement;
        html.classList.add("bpp-menu-bez-animacji");
        zdejmijWybor();
        zamknijWielokolumnowe(null);
        zamknijZwykle();
        if (trybAkordeonu()) {
          calyPasek.style.display = "none";
          document
            .querySelectorAll("[data-responsive-toggle] .bpp-ikona-menu")
            .forEach(function (b) {
              b.setAttribute("aria-expanded", "false");
            });
        }
        setTimeout(function () {
          html.classList.remove("bpp-menu-bez-animacji");
        }, 0);
      });
    }

    // Akordeon: najechanie myszą (wąskie okno na komputerze) nie rozwija
    // pozycji. Foundation nasłuchuje najechania przez mouseover/mouseout
    // (tak jQuery realizuje mouseenter/mouseleave).
    ["mouseover", "mouseout"].forEach(function (typ) {
      menuGlowne.addEventListener(
        typ,
        function (e) {
          if (trybAkordeonu()) {
            e.stopPropagation();
          }
        },
        true,
      );
    });

    if (window.jQuery) {
      // Foundation otworzyło zwykłe podmenu (mysz, dotyk albo klawiatura).
      window
        .jQuery(".top-bar .dropdown.menu")
        .on("show.zf.dropdownMenu", function (e, $sub) {
          zwolnijPoleFormularza();
          zamknijWielokolumnowe(null);
          var sub = $sub && $sub[0];
          if (!sub) {
            return;
          }
          if (trybAkordeonu()) {
            pokazWPanelu(sub.parentElement);
          } else if (dotykPrzedChwila()) {
            ograniczWysokosc(sub.parentElement, sub);
          }
        });

      // Menu na telefonie otwarte ikoną — dopasuj jego wysokość do ekranu.
      window
        .jQuery(document)
        .on(
          "toggled.zf.responsiveToggle",
          "[data-responsive-toggle]",
          ustawGoreMenu,
        );
    }
    ustawGoreMenu();
    window.addEventListener("resize", ustawGoreMenu);

    // --- Mysz ------------------------------------------------------------
    // Widocznością steruje tu skrypt (style w atrybucie), nie samo :hover:
    // pokazanie od razu, schowanie pozostałych od razu, a własnego —
    // dopiero po CZAS_ZAMYKANIA_MS od zjechania kursorem.

    pozycje.forEach(function (li) {
      var sub = podmenu(li);

      li.addEventListener("mouseenter", function () {
        if (dotykPrzedChwila() || trybAkordeonu()) {
          return;
        }
        if (sub) {
          zwolnijPoleFormularza();
        }
        if (li.classList.contains("has-submenu")) {
          ustawStrone(li, sub);
        }
        anulujZamykanie(li);
        pokazMysza(sub);

        pozycje.forEach(function (inne) {
          if (inne !== li) {
            anulujZamykanie(inne);
            schowajMysza(podmenu(inne));
          }
        });
        zamknijWielokolumnowe(li);
      });

      li.addEventListener("mouseleave", function (e) {
        if (dotykPrzedChwila() || trybAkordeonu()) {
          return;
        }
        var naInnaPozycje =
          e.relatedTarget &&
          e.relatedTarget.closest &&
          e.relatedTarget.closest(".dropdown.menu > li");
        if (naInnaPozycje) {
          return;
        }
        anulujZamykanie(li);
        zegary.set(
          li,
          setTimeout(function () {
            zegary.delete(li);
            schowajMysza(sub);
            if (li.classList.contains("has-submenu")) {
              ustawOtwarte(li, false);
            }
          }, CZAS_ZAMYKANIA_MS),
        );
      });
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
