/* Podpowiedzi DjangoQL: odśwież listę, gdy przyjdzie opis pól.
 *
 * Widżet podpowiedzi (djangoql/js/completion.js z pakietu djangoql-iplweb)
 * pobiera opis pól (introspekcję) osobnym żądaniem i dopóki go nie ma, nie
 * umie nic podpowiedzieć, więc lista się nie pokazuje. Po nadejściu opisu
 * tylko go zapamiętuje, do listy nie wraca. Kto zaczął pisać wcześniej
 * (wolne łącze, obciążony serwer), nie dostawał więc podpowiedzi, dopóki nie
 * nacisnął kolejnego klawisza. Ten plik dokłada brakujące odświeżenie.
 *
 * Lista nie otwiera się sama po wejściu na stronę: tylko wtedy, gdy ktoś już
 * pisał lub kliknął w polu i go nie opuścił (ani nie zamknął listy Escape).
 *
 * Plik MUSI być ładowany po completion.js, a przed utworzeniem widżetu.
 */
(function () {
  "use strict";

  function czekaNaPodpowiedzi(widzet) {
    var pole = widzet.textarea;
    if (!pole || !widzet.completion || !widzet.completionEnabled) {
      return false;
    }
    if (document.activeElement !== pole) {
      return false;
    }
    if (widzet._bppCzekaNaOpis || widzet.completion.style.display === "block") {
      return true;
    }
    // Edytor źródła danych raportu tworzy widżet dopiero, gdy ma opis pól, więc
    // wcześniejszego pisania widżet nie widział — zdradza je zmieniona wartość.
    return typeof widzet.options.introspections !== "string" &&
      pole.value !== pole.defaultValue;
  }

  function install(DjangoQL) {
    if (!DjangoQL || !DjangoQL.prototype) {
      return false;
    }
    var proto = DjangoQL.prototype;
    if (proto._bppOdswiezaPoOpisiePol) {
      return false;
    }
    var wczytaj = proto.loadIntrospections;
    var pokaz = proto.popupCompletion;
    var schowaj = proto.hideCompletion;

    // Klawisz albo kliknięcie w polu. Bez opisu pól widżet nic nie pokaże
    // (sam woła wtedy hideCompletion) — zapamiętaj, że ktoś czeka.
    proto.popupCompletion = function () {
      pokaz.apply(this, arguments);
      this._bppCzekaNaOpis = !this.currentModel;
    };

    // Escape, wyjście z pola, wyłączenie podpowiedzi: już nikt nie czeka.
    proto.hideCompletion = function () {
      this._bppCzekaNaOpis = false;
      return schowaj.apply(this, arguments);
    };

    proto.loadIntrospections = function (opis) {
      var widzet = this;
      if (typeof opis === "string") {
        // Adres: po pobraniu wróć tu z gotowym opisem (gałąź niżej).
        this.getJson(opis, {
          success: function (dane) {
            widzet.loadIntrospections(dane);
          },
        });
        return;
      }
      wczytaj.call(this, opis);
      // Konstruktor widżetu woła tę metodę, zanim ustawi pole i listę —
      // dlatego odświeżamy dopiero po nim.
      window.setTimeout(function () {
        if (widzet.currentModel && czekaNaPodpowiedzi(widzet)) {
          widzet.popupCompletion();
        }
      }, 0);
    };
    proto._bppOdswiezaPoOpisiePol = true;
    return true;
  }

  // Na namespace — testowalne jednostkowo na atrapie widżetu.
  window.bppDjangoQLOpisPol = { install: install };

  install(window.DjangoQL);
})();
