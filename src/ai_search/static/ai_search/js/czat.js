/*
 * Czat z bazą (BETA). Wysyła wiadomość bez przeładowania strony i dopisuje turę
 * rozmowy przysłaną przez serwer jako HTML (ai_search/_tura.html). Etapy pracy
 * przychodzą gniazdem powiadomień, jak w postep.js.
 *
 * Teksty są w szablonie (data-*). Bez skryptu formularze działają zwyczajnie.
 */
(function () {
    "use strict";

    var czat = document.querySelector("[data-ai-czat]");
    if (!czat) {
        return;
    }
    var rozmowa = czat.querySelector("[data-ai-rozmowa]");
    var formularz = czat.querySelector("[data-ai-pole]");
    var pole = formularz.querySelector("textarea");
    var wyslij = formularz.querySelector("button");
    var postep = czat.querySelector("[data-ai-postep]");
    var blad = czat.querySelector("[data-ai-blad]");
    var przewijane = czat.querySelector("[data-ai-przewijane]");
    var historia = czat.querySelector("[data-ai-historia]");
    var numer = 0;
    var trwa = false;

    function liczba(n, poPrzecinku) {
        return Number(n).toLocaleString(document.documentElement.lang || "pl", {
            minimumFractionDigits: poPrzecinku || 0,
            maximumFractionDigits: poPrzecinku || 0
        });
    }

    // Licznik rośnie, gdy model pisze; na końcu dostawca podaje dokładne liczby.
    function pokazLicznik(dane) {
        var licznik = postep.querySelector("[data-ai-licznik]");
        if (dane.tokeny === undefined) {
            licznik.textContent = "";
        } else if (dane.wyslane === undefined) {
            licznik.textContent = czat.getAttribute("data-tokeny")
                .replace("[odebrane]", liczba(dane.tokeny));
        } else {
            licznik.textContent = czat.getAttribute("data-tokeny-razem")
                .replace("[odebrane]", liczba(dane.tokeny))
                .replace("[wyslane]", liczba(dane.wyslane));
            if (dane.koszt !== undefined) { // serwer wysyła go superużytkownikowi
                licznik.textContent += czat.getAttribute("data-koszt")
                    .replace("[koszt]", liczba(dane.koszt, 4));
            }
        }
        // Zapytanie albo pytanie do użytkownika, w miarę jak powstaje.
        postep.querySelector("[data-ai-podglad]").textContent =
            dane.kierunek ? dane.tekst || "" : "";
    }

    function pokazEtap(nazwa, szczegoly) {
        var opis = czat.getAttribute("data-etap-" + nazwa);
        if (!opis) {
            return;
        }
        var etap = postep.querySelector("[data-ai-etap]");
        if (etap.textContent !== opis) { // czytnik ekranu: tylko zmiany etapu
            etap.textContent = opis;
        }
        postep.querySelector("[data-ai-szczegoly]").textContent = szczegoly || "";
    }

    // Przewija się tylko rozmowa, nie strona: górę elementu dajemy na górę.
    function przewin(element) {
        przewijane.scrollTop += element.getBoundingClientRect().top -
            przewijane.getBoundingClientRect().top;
    }

    function zablokuj(tak) {
        trwa = tak;
        wyslij.disabled = tak;
        postep.hidden = !tak;
        czat.setAttribute("aria-busy", String(tak));
    }

    function dodajPytanie(tekst) {
        // Od razu widać własną wiadomość; serwer przyśle całą turę zamiast niej.
        var li = document.createElement("li");
        li.className = "ai-czat__tura";
        var pytanie = document.createElement("div");
        pytanie.className = "ai-czat__pytanie";
        pytanie.textContent = tekst;
        li.appendChild(pytanie);
        rozmowa.appendChild(li);
        return li;
    }

    function przyjmij(dane, tymczasowa) {
        var nowa = new DOMParser().parseFromString(dane.html, "text/html")
            .querySelector("[data-ai-tura]");
        rozmowa.querySelectorAll("[data-ai-wybor]").forEach(function (wybor) {
            wybor.disabled = true;
        });
        tymczasowa.replaceWith(nowa);
        // Nowa rozmowa dostała własny adres: odświeżenie i „wstecz” wracają do niej.
        window.history.replaceState(null, "", dane.adres);
        czat.querySelectorAll("[data-ai-czat-form]").forEach(function (f) {
            f.setAttribute("action", dane.adres);
        });
        // xss-ok: szablon _historia.html z serwera, dane z ucieczką znaków
        historia.innerHTML = dane.historia;
        var odpowiedz = nowa.querySelector("[data-ai-odpowiedz]");
        odpowiedz.focus({ preventScroll: true }); // czytnik ekranu czyta odpowiedź
        przewin(nowa);
    }

    function odczytaj(odpowiedz) {
        if (odpowiedz.redirected) { // np. sesja wygasła: strona logowania
            window.location.assign(odpowiedz.url);
            return null;
        }
        if (odpowiedz.status === 400) {
            return odpowiedz.json().then(function (dane) {
                var powod = new Error(dane.blad);
                powod.komunikat = dane.blad; // dla użytkownika
                throw powod;
            });
        }
        if (!odpowiedz.ok) {
            throw new Error("Czat z bazą: HTTP " + odpowiedz.status);
        }
        return odpowiedz.json();
    }

    function pokazBlad(tekst) {
        blad.textContent = tekst || czat.getAttribute("data-blad");
        blad.hidden = false;
        przewin(blad);
    }

    // Łapka w dół i zgłoszenie do pomocy: serwer odsyła tę samą turę na nowo.
    function wyslijOcene(form, przycisk) {
        var dane = new FormData(form);
        if (przycisk && przycisk.name) {
            dane.append(przycisk.name, przycisk.value);
        }
        blad.hidden = true;
        przycisk.disabled = true; // drugie kliknięcie = drugie zgłoszenie
        fetch(form.getAttribute("action"), {
            method: "POST",
            body: new URLSearchParams(dane),
            headers: {
                "X-BPP-AI-Strona": czat.getAttribute("data-strona"),
                "X-BPP-AI-Pytanie": String(numer)
            }
        }).then(odczytaj).then(function (wynik) {
            if (!wynik) {
                return;
            }
            var nowa = new DOMParser().parseFromString(wynik.html, "text/html")
                .querySelector("[data-ai-tura]");
            form.closest("[data-ai-tura]").replaceWith(nowa);
            (nowa.querySelector("textarea") ||
                nowa.querySelector("[data-ai-odpowiedz]")).focus({ preventScroll: true });
            // Formularz pod ostatnią odpowiedzią byłby poza widocznym obszarem.
            przewijane.scrollTop += Math.max(0, nowa.getBoundingClientRect().bottom -
                przewijane.getBoundingClientRect().bottom);
        }).catch(function (powod) {
            console.error("Czat z bazą: błąd oceny", powod);
            przycisk.disabled = false;
            pokazBlad(powod.komunikat);
        });
    }

    czat.addEventListener("submit", function (e) {
        e.preventDefault();
        if (e.target.matches("[data-ai-ocena-form]")) {
            wyslijOcene(e.target, e.submitter);
            return;
        }
        if (trwa) {
            return; // drugie kliknięcie = drugie płatne pytanie
        }
        var form = e.target;
        var przycisk = e.submitter;
        var dane = new FormData(form);
        var tekst = pole.value.trim();
        if (form !== formularz) {
            dane.append(przycisk.name, przycisk.value);
            tekst = (przycisk.querySelector("strong") || przycisk).textContent.trim();
        } else if (!tekst) {
            return;
        }
        numer += 1;
        blad.hidden = true;
        var start = czat.querySelector("[data-ai-start]");
        if (start) {
            start.hidden = true;
        }
        var tymczasowa = dodajPytanie(tekst);
        zablokuj(true);
        pokazEtap("wysylanie");
        pokazLicznik({});
        if (form === formularz) {
            pole.value = "";
        }
        przewin(postep);
        // getAttribute: pole o nazwie „action” przesłoniłoby form.action.
        fetch(form.getAttribute("action"), {
            method: "POST",
            body: new URLSearchParams(dane),
            headers: {
                "X-BPP-AI-Strona": czat.getAttribute("data-strona"),
                "X-BPP-AI-Pytanie": String(numer)
            }
        }).then(odczytaj).then(function (wynik) {
            zablokuj(false);
            if (wynik && wynik.przejdz) { // trzeba ponownie zaakceptować informację
                window.location.assign(wynik.przejdz);
            } else if (wynik) {
                przyjmij(wynik, tymczasowa);
            }
        }).catch(function (powod) {
            console.error("Czat z bazą: błąd", powod);
            zablokuj(false);
            tymczasowa.remove();
            if (start && !rozmowa.children.length) {
                start.hidden = false;
            }
            if (form === formularz) {
                pole.value = tekst; // nie każemy pisać drugi raz
            }
            pokazBlad(powod.komunikat);
        });
    });

    pole.addEventListener("keydown", function (e) {
        // isComposing: Enter zatwierdza wtedy znak z klawiatury ekranowej (IME).
        if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
            e.preventDefault();
            formularz.requestSubmit(wyslij);
        }
    });

    // Tokeny i koszt pod gotowymi odpowiedziami można schować (licznik na żywo
    // zostaje); przeglądarka zapamiętuje wybór.
    var KOSZT = "bpp-ai-czat-bez-kosztu";
    var koszt = czat.querySelector("[data-ai-koszt]");
    function pokazKoszt(ukryty) {
        czat.classList.toggle("ai-czat--bez-kosztu", ukryty);
        koszt.textContent = koszt.getAttribute(ukryty ? "data-pokaz" : "data-ukryj");
    }
    pokazKoszt(window.localStorage.getItem(KOSZT) === "1");
    koszt.hidden = false;
    koszt.addEventListener("click", function () {
        var ukryty = !czat.classList.contains("ai-czat--bez-kosztu");
        window.localStorage.setItem(KOSZT, ukryty ? "1" : "0");
        pokazKoszt(ukryty);
    });

    // Na wąskim ekranie lista rozmów jest schowana za przyciskiem.
    var przelacznik = czat.querySelector("[data-ai-historia-przelacz]");
    przelacznik.addEventListener("click", function () {
        var otwarta = przelacznik.getAttribute("aria-expanded") !== "true";
        przelacznik.setAttribute("aria-expanded", String(otwarta));
        czat.classList.toggle("ai-czat--historia", otwarta);
    });

    czat.addEventListener("click", function (e) {
        var przyklad = e.target.closest("[data-ai-przyklad]");
        if (przyklad) { // wstawia, nie wysyła: pytanie kosztuje
            pole.value = przyklad.getAttribute("data-ai-przyklad");
            pole.focus();
        }
    });

    // Gniazdo jest jedno na stronę; nasze wiadomości mają klucz „ai_postep”.
    var kanaly = window.channelsBroadcast;
    var addMessage = kanaly.addMessage;
    kanaly.addMessage = function (wiadomosc) {
        var dane = wiadomosc.ai_postep;
        if (!dane) {
            addMessage.call(kanaly, wiadomosc);
        } else if (trwa && dane.pytanie === String(numer)) {
            var nazwy = ["osoby", "slowniki", "pomoc"].indexOf(dane.etap) !== -1;
            pokazEtap(dane.etap, nazwy ? dane.tekst : "");
            if (dane.tokeny !== undefined) { // zostaje też w następnych etapach
                pokazLicznik(dane);
            }
        }
    };

    if (rozmowa.lastElementChild) {
        przewin(rozmowa.lastElementChild);
    }
})();
