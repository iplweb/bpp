/*
 * Postęp pytania do AI na żywo („Szukaj własnymi słowami”).
 *
 * Pytanie wysyła skrypt, a nie przeglądarka: strona zostaje otwarta i przez
 * gniazdo powiadomień (channels_broadcast) dostaje na swoim kanale kolejne
 * etapy, liczbę tokenów i to, do czego zmierza odpowiedź (ai_search/postep.py).
 * Serwer odpowiada adresem do otwarcia (JSON) albo stroną z komunikatem, który
 * pokazujemy w tym samym okienku — strona pod spodem się nie rusza.
 *
 * Teksty są w szablonie (data-*). Bez skryptu formularz działa zwyczajnie.
 */
(function () {
    "use strict";

    var form = document.querySelector("[data-ai-search-form]");
    var okno = document.querySelector("[data-ai-postep]");
    if (!form || !okno || typeof okno.showModal !== "function") {
        return;
    }
    var lista = okno.querySelector("[data-ai-etapy]");
    var ogloszenie = okno.querySelector("[data-ai-ogloszenie]");
    var odpowiedzAI = okno.querySelector("[data-ai-odpowiedz]");
    var zamknij = okno.querySelector("[data-ai-zamknij]");
    var sterowanie = null; // AbortController trwającego pytania
    var numer = 0; // odróżnia wiadomości anulowanego pytania od bieżącego
    var etap = null; // {nazwa, start, czas, szczegoly, podglad}
    var zegar = null;

    function liczba(n) {
        return Number(n).toLocaleString(document.documentElement.lang || "pl");
    }

    function pokazCzas() {
        etap.czas.textContent =
            liczba(Math.floor((Date.now() - etap.start) / 1000)) + " s";
    }

    function zakonczEtap() {
        if (etap) {
            pokazCzas();
            etap.element.classList.remove("ai-postep__etap--trwa");
            etap = null;
        }
    }

    function dodaj(rodzic, znacznik, klasa) {
        var element = document.createElement(znacznik);
        element.className = klasa;
        // Spacja, żeby czytnik ekranu nie sklejał opisu z czasem i licznikiem.
        rodzic.append(" ", element);
        return element;
    }

    function nowyEtap(nazwa) {
        var opis = lista.getAttribute("data-etap-" + nazwa);
        zakonczEtap();
        var li = dodaj(lista, "li", "ai-postep__etap ai-postep__etap--trwa");
        dodaj(li, "span", "ai-postep__opis").textContent = opis;
        etap = {
            nazwa: nazwa,
            element: li,
            start: Date.now(),
            czas: dodaj(li, "span", "ai-postep__czas"),
            szczegoly: dodaj(li, "span", "ai-postep__szczegoly"),
            podglad: dodaj(li, "div", "ai-postep__podglad")
        };
        // Czytnik ekranu słyszy etapy, a nie każdą zmianę licznika.
        ogloszenie.textContent = opis;
        pokazCzas();
    }

    function odbierz(dane) {
        if (!sterowanie || dane.pytanie !== String(numer) || !lista.hasAttribute("data-etap-" + dane.etap)) {
            return;
        }
        if (!etap || etap.nazwa !== dane.etap) {
            nowyEtap(dane.etap);
        }
        if (dane.tokeny !== undefined) {
            etap.szczegoly.textContent = dane.wyslane === undefined
                ? lista.getAttribute("data-tokeny")
                    .replace("[odebrane]", liczba(dane.tokeny))
                : lista.getAttribute("data-tokeny-razem")
                    .replace("[odebrane]", liczba(dane.tokeny))
                    .replace("[wyslane]", liczba(dane.wyslane));
        }
        if (dane.kierunek || dane.tekst) {
            etap.podglad.replaceChildren();
            if (dane.kierunek) {
                dodaj(etap.podglad, "span", "ai-postep__kierunek").textContent =
                    lista.getAttribute("data-kierunek-" + dane.kierunek);
            }
            // Odmowa, wskazówka i hasła do dokumentacji to zdania do człowieka;
            // reszta to zapytanie, które pokazujemy jak kod.
            var slowa = ["odmowa", "pomoc", "dokumentacja"]
                .indexOf(dane.kierunek) !== -1;
            if (dane.tekst) {
                var kod = dane.kierunek && !slowa;
                dodaj(etap.podglad, kod ? "code" : "span", "ai-postep__tekst")
                    .textContent = dane.tekst;
            }
            etap.element.classList.toggle(
                "ai-postep__etap--odmowa", dane.kierunek === "odmowa"
            );
            etap.element.classList.toggle("ai-postep__etap--slowa", slowa);
        }
    }

    function rozpocznij(pytanie) {
        sterowanie = new AbortController();
        numer += 1;
        lista.replaceChildren();
        odpowiedzAI.replaceChildren();
        okno.querySelector("[data-ai-pytanie]").textContent = pytanie;
        zamknij.textContent = zamknij.getAttribute("data-anuluj");
        nowyEtap("wysylanie");
        zegar = window.setInterval(function () {
            if (etap) {
                pokazCzas();
            }
        }, 500);
        okno.showModal();
    }

    function zakoncz() {
        sterowanie = null;
        window.clearInterval(zegar);
        zakonczEtap();
        zamknij.textContent = zamknij.getAttribute("data-popraw");
    }

    function pokazWynik(html) {
        var nowa = new DOMParser().parseFromString(html, "text/html");
        var wynik = nowa.querySelector("[data-ai-wynik]");
        var pola = nowa.querySelector("[data-ai-pola]");
        if (!wynik || !pola) {
            throw new Error("Odpowiedź bez wyniku pytania do AI");
        }
        zakoncz();
        if (wynik.children.length) {
            // Odmowa i wskazówka są w komunikacie — podgląd by je powtarzał.
            lista.querySelectorAll(".ai-postep__etap--slowa .ai-postep__podglad")
                .forEach(function (podglad) { podglad.remove(); });
            odpowiedzAI.replaceChildren.apply(odpowiedzAI, wynik.childNodes);
        } else { // błąd przy polu, np. pytanie z samych spacji
            document.querySelector("[data-ai-pola]").replaceWith(pola);
            okno.close();
        }
    }

    function pokazBlad() {
        var ramka = document.createElement("div");
        ramka.className = "callout alert";
        ramka.setAttribute("role", "alert");
        ramka.textContent = okno.getAttribute("data-blad");
        zakoncz();
        odpowiedzAI.replaceChildren(ramka);
    }

    function obsluz(odpowiedz) {
        if (!odpowiedz.ok) {
            throw new Error("Pytanie do AI: HTTP " + odpowiedz.status);
        }
        if (odpowiedz.redirected) { // np. sesja wygasła — strona logowania
            window.location.assign(odpowiedz.url);
            return null;
        }
        var typ = odpowiedz.headers.get("Content-Type") || "";
        if (typ.indexOf("application/json") === 0) {
            return odpowiedz.json().then(function (dane) {
                // Okienko zostaje, dopóki przeglądarka nie pokaże wyników.
                odbierz({ etap: "otwieranie", pytanie: String(numer) });
                window.location.assign(dane.adres);
            });
        }
        return odpowiedz.text().then(pokazWynik);
    }

    form.addEventListener("submit", function (e) {
        e.preventDefault();
        if (sterowanie) {
            return; // drugie kliknięcie = drugie płatne pytanie
        }
        var dane = new FormData(form);
        rozpocznij(dane.get("pytanie"));
        fetch(form.action, {
            method: "POST",
            body: new URLSearchParams(dane),
            signal: sterowanie.signal,
            headers: {
                "X-BPP-AI-Strona": okno.getAttribute("data-strona"),
                "X-BPP-AI-Pytanie": String(numer)
            }
        }).then(obsluz).catch(function (blad) {
            if (blad.name === "AbortError") {
                return; // anulowane przez użytkownika
            }
            console.error("Pytanie do AI nie powiodło się", blad);
            pokazBlad();
        });
    });

    zamknij.addEventListener("click", function () { okno.close(); });

    // Przycisk albo Esc. Trwające pytanie przestaje nas obchodzić; serwer
    // dokończy je i zapisze w dzienniku, bo i tak jest opłacone.
    okno.addEventListener("close", function () {
        if (sterowanie) {
            var porzucone = sterowanie;
            zakoncz();
            porzucone.abort();
        }
    });

    // Gniazdo jest jedno na stronę; nasze wiadomości mają klucz „ai_postep”.
    var kanaly = window.channelsBroadcast;
    var addMessage = kanaly.addMessage;
    kanaly.addMessage = function (wiadomosc) {
        if (wiadomosc.ai_postep) {
            odbierz(wiadomosc.ai_postep);
        } else {
            addMessage.call(kanaly, wiadomosc);
        }
    };

    // Powrót „wstecz” z wyników: strona z pamięci przeglądarki ma otwarte
    // okienko i zamknięte gniazdo.
    window.addEventListener("pageshow", function (e) {
        if (e.persisted) {
            okno.close();
            kanaly.init(document.getElementById("extra-channels").textContent);
        }
    });
})();
