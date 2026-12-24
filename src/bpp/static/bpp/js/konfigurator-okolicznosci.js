/*
 * Konfigurator wyglądu, krok „Okoliczności”: żałoba, święta, własna okazja
 * (bpp/views/konfigurator_okolicznosci.py).
 *
 * Każda karta to osobny formularz z własnym „Zapisz”, który działa od razu na
 * stronie. Nie ma związku z „Zastosuj” ani z plikiem motywu. Podgląd pokazuje
 * nakładkę zapisaną w bazie, niezależnie od daty i od tego, czy jest włączona.
 */
(function () {
    "use strict";

    var konfigurator = window.BppKonfigurator;
    var stan = JSON.parse(document.getElementById("konfigurator-okolicznosci").textContent);
    var elAktywna = document.getElementById("okolicznosc-aktywna");
    var elStale = document.getElementById("okolicznosci-stale");
    var elWlasne = document.getElementById("okolicznosci-wlasne");
    var elDodaj = document.getElementById("okolicznosc-dodaj");
    var podgladana = "";
    var licznikPol = 0;

    var OPISY = {
        zaloba:
            "Strona czarno-biała, kir na pasku menu i opcjonalny komunikat. Zalogowana obsługa " +
            "widzi tak stronę główną; na pozostałych ma kolory, bo używa tam narzędzi.",
        boze_narodzenie: "Choinka z mieniącymi się lampkami na pasku menu. Zwykle 20–27 grudnia.",
        nowy_rok: "Nowy rok (cyframi) i fajerwerki na pasku menu. Zwykle od 31 grudnia do 2 stycznia.",
        wielkanoc:
            "Bazie i pisanki na pasku menu. Od Wielkiego Czwartku do Poniedziałku " +
            "Wielkanocnego; data liczy się sama co roku.",
        wlasna: "Na przykład jubileusz uczelni albo konferencja.",
    };

    // Dodatkowe słowa dla „Szukaj opcji” — obok tytułu, opisu i etykiet pól.
    var SLOWA = {
        zaloba: "okoliczności pogrzeb śmierć żegnamy szara czarna wstążka",
        boze_narodzenie: "okoliczności święta wigilia gwiazdka",
        nowy_rok: "okoliczności święta sylwester sztuczne ognie",
        wielkanoc: "okoliczności święta jajka",
        wlasna: "okoliczności święta rocznica wydarzenie",
    };

    function el(nazwa, atrybuty, dzieci) {
        var e = document.createElement(nazwa);
        Object.keys(atrybuty || {}).forEach(function (k) {
            if (k === "tekst") e.textContent = atrybuty[k];
            else if (atrybuty[k] === true) e.setAttribute(k, "");
            else if (atrybuty[k] !== false) e.setAttribute(k, atrybuty[k]);
        });
        (dzieci || []).forEach(function (d) {
            if (d) e.appendChild(d);
        });
        return e;
    }

    function dataPoPolsku(iso) {
        return iso ? iso.split("-").reverse().join(".") : "";
    }

    function dodajDni(iso, dni) {
        var d = new Date(iso + "T00:00:00Z");
        d.setUTCDate(d.getUTCDate() + dni);
        return d.toISOString().slice(0, 10);
    }

    function pole(nazwa, etykieta, atrybuty, zablokowane) {
        licznikPol += 1;
        var id = "okolicznosc-pole-" + licznikPol;
        var wejscie = { id: id, name: nazwa, class: "tekst", disabled: zablokowane };
        Object.keys(atrybuty).forEach(function (k) {
            wejscie[k] = atrybuty[k];
        });
        return el("div", { class: "pole", "data-pole": nazwa }, [
            el("label", { for: id, tekst: etykieta }),
            el("input", wejscie),
            el("div", { class: "blad", hidden: true }),
        ]);
    }

    function jestCoRoku(o) {
        return o.rodzaj !== "zaloba" && o.rodzaj !== "wlasna";
    }

    function kluczPodgladu(o) {
        return o.rodzaj === "wlasna" ? "wlasna-" + o.id : o.rodzaj;
    }

    function opisTerminu(o) {
        if (!o.poczatek) return "";
        var okres = dataPoPolsku(o.poczatek) + " – " + dataPoPolsku(o.koniec);
        if (!o.wlaczona) return "wyłączona";
        if (o.koniec < stan.dzis) return "zakończona (" + okres + ")";
        return (o.poczatek <= stan.dzis ? "trwa: " : "zaplanowana: ") + okres;
    }

    function polaKarty(o, blokada) {
        if (o.rodzaj !== "zaloba" && o.rodzaj !== "wlasna") {
            return [
                el("p", {
                    class: "opis-maly",
                    tekst:
                        "Najbliższy termin: " +
                        dataPoPolsku(o.poczatek) + " – " + dataPoPolsku(o.koniec) + ".",
                }),
                pole("dni_wczesniej", "Zacznij wcześniej o dni", { type: "number", min: 0, max: 14, value: o.dni_wczesniej }, blokada),
                pole("dni_dluzej", "Skończ później o dni", { type: "number", min: 0, max: 14, value: o.dni_dluzej }, blokada),
            ];
        }
        var zaloba = o.rodzaj === "zaloba";
        // Żałoba już zakończona albo nowa: proponujemy trzy dni od dziś.
        var nowe = !o.poczatek || (zaloba && o.koniec < stan.dzis);
        return [
            zaloba ? null : pole("nazwa", "Nazwa (tylko do tej listy)", { type: "text", maxlength: 100, value: o.nazwa }, blokada),
            pole("poczatek", "Od", { type: "date", value: nowe ? stan.dzis : o.poczatek }, blokada),
            pole("koniec", "Do (włącznie)", { type: "date", value: nowe ? dodajDni(stan.dzis, 2) : o.koniec }, blokada),
            pole("komunikat", "Komunikat nad treścią (opcjonalnie)", { type: "text", maxlength: 200, value: o.komunikat }, blokada),
            pole("komunikat_en", "Komunikat na stronie angielskiej (opcjonalnie)", { type: "text", maxlength: 200, value: o.komunikat_en }, blokada),
            zaloba || !o.grafika_url
                ? null
                : el("p", {}, [el("img", { class: "okolicznosc-miniatura", src: o.grafika_url, alt: "Obecna grafika" })]),
            zaloba
                ? null
                : pole("grafika", o.grafika_url ? "Zmień grafikę" : "Grafika na pasek menu (SVG, PNG, JPG, WebP, GIF)", { type: "file", accept: ".svg,.png,.jpg,.jpeg,.webp,.gif" }, blokada),
        ];
    }

    function wyslij(adres, dane) {
        return fetch(adres, {
            method: "POST",
            credentials: "same-origin",
            headers: { "X-CSRFToken": konfigurator.csrf(), Accept: "application/json" },
            body: dane,
        }).then(function (r) {
            if (r.status === 400) {
                return r.json().then(function (d) {
                    return { bledy: d.bledy };
                });
            }
            if (!r.ok) throw new Error("serwer odpowiedział " + r.status);
            return r.json();
        });
    }

    function nieUdaloSie(e) {
        console.error(e);
        konfigurator.ustawStatus("Nie zapisano: " + e.message, true);
    }

    function przyjmij(odp, komunikat) {
        stan = odp.stan;
        pokaz();
        konfigurator.ustawStatus(komunikat);
        // Podgląd bierze nakładkę z bazy, więc po zapisie czytamy go od nowa.
        konfigurator.pokazOkolicznosc(podgladana);
    }

    function pokazBledy(karta, bledy) {
        karta.querySelectorAll(".blad").forEach(function (b) {
            b.hidden = true;
        });
        Object.keys(bledy).forEach(function (nazwa) {
            var miejsce = karta.querySelector('[data-pole="' + nazwa + '"] .blad');
            if (miejsce) {
                miejsce.textContent = bledy[nazwa].join(" ");
                miejsce.hidden = false;
            }
        });
        konfigurator.ustawStatus("Nie zapisano — popraw zaznaczone pola.", true);
    }

    function zapisz(o, karta) {
        // Na produkcji minifikacja HTML usuwa z <button> domyślne type="submit".
        var przycisk = karta.querySelector('button:not([type]), [type="submit"]');
        przycisk.disabled = true;
        wyslij(stan.adres_zapisz, new FormData(karta))
            .then(function (odp) {
                if (odp.bledy) {
                    pokazBledy(karta, odp.bledy);
                    return;
                }
                przyjmij(odp, "Zapisano: " + o.tytul + ".");
            })
            .catch(nieUdaloSie)
            .finally(function () {
                przycisk.disabled = false;
            });
    }

    function ustawPodglad(klucz) {
        podgladana = klucz;
        document.querySelectorAll("[data-podglad-okolicznosci]").forEach(function (b) {
            b.setAttribute("aria-pressed", String(b.dataset.podgladOkolicznosci === klucz));
        });
        konfigurator.pokazOkolicznosc(klucz);
    }

    function karta(o) {
        var blokada = !o.mozna_zmienic;
        var przyciski = [];
        if (!blokada) {
            przyciski.push(el("button", { type: "submit", class: "glowny", tekst: "Zapisz" }));
        }
        // Nowa „Własna” nie ma jeszcze czego pokazać.
        var klucz = o.rodzaj !== "wlasna" || o.id ? kluczPodgladu(o) : "";
        if (klucz) {
            var podglad = el("button", {
                type: "button",
                "data-podglad-okolicznosci": klucz,
                "aria-pressed": String(podgladana === klucz),
                tekst: "Pokaż na podglądzie",
            });
            podglad.addEventListener("click", function () {
                ustawPodglad(podgladana === klucz ? "" : klucz);
            });
            przyciski.push(podglad);
        }
        if (o.rodzaj === "wlasna" && o.id && !blokada) {
            var usun = el("button", { type: "button", tekst: "Usuń" });
            usun.addEventListener("click", function () {
                if (podgladana === kluczPodgladu(o)) podgladana = "";
                wyslij(stan.adres_usun.replace("{id}", o.id))
                    .then(function (odp) {
                        przyjmij(odp, "Usunięto: " + (o.nazwa || o.tytul) + ".");
                    })
                    .catch(nieUdaloSie);
            });
            przyciski.push(usun);
        }
        var coRoku = jestCoRoku(o);
        var formularz = el("form", { class: "sekcja-tresc", novalidate: true }, [
            el("p", { class: "opis-maly", tekst: OPISY[o.rodzaj] }),
            el("input", { type: "hidden", name: "rodzaj", value: o.rodzaj }),
            o.id ? el("input", { type: "hidden", name: "id", value: o.id }) : null,
            el("label", { class: "tak-nie" }, [
                el("input", { type: "checkbox", name: "wlaczona", checked: o.wlaczona, disabled: blokada }),
                el("span", { tekst: coRoku ? "Włączaj co roku" : "Włączona" }),
            ]),
        ].concat(polaKarty(o, blokada), [
            blokada ? el("p", { class: "opis-maly", tekst: "Zmienić może tylko superużytkownik." }) : null,
            el("div", { class: "przyciski" }, przyciski),
        ]));
        formularz.addEventListener("submit", function (ev) {
            ev.preventDefault();
            if (!blokada) zapisz(o, formularz);
        });
        var naglowek = el("summary", {}, [
            el("span", { tekst: o.nazwa || o.tytul }),
            el("span", { class: "okolicznosc-termin", tekst: opisTerminu(o) }),
        ]);
        var sekcja = el("details", { class: "sekcja", "data-okolicznosc": o.id || o.rodzaj, "data-szukaj": SLOWA[o.rodzaj] }, [naglowek, formularz]);
        return sekcja;
    }

    function pokazAktywna() {
        var a = stan.aktywna;
        elAktywna.textContent = "";
        elAktywna.hidden = !a;
        if (!a) return;
        elAktywna.appendChild(
            el("span", { tekst: "Teraz na stronie: " + a.nazwa + ", do " + dataPoPolsku(a.koniec) + ". " }),
        );
        if (!a.mozna_zmienic) return;
        var b = el("button", { type: "button", tekst: "Wyłącz teraz" });
        b.addEventListener("click", function () {
            wyslij(stan.adres_wylacz.replace("{id}", a.id))
                .then(function (odp) {
                    przyjmij(
                        odp,
                        "Wyłączono: " + a.nazwa + "." +
                            (a.co_roku ? " Nie włączy się też w następnych latach." : ""),
                    );
                })
                .catch(nieUdaloSie);
        });
        elAktywna.appendChild(b);
    }

    function pokaz() {
        var otwarte = Array.prototype.map.call(
            document.querySelectorAll("details[data-okolicznosc][open]"),
            function (d) {
                return d.dataset.okolicznosc;
            },
        );
        [[elStale, stan.stale], [elWlasne, stan.wlasne]].forEach(function (para) {
            para[0].textContent = "";
            para[1].forEach(function (o) {
                var k = karta(o);
                // Nowa żałoba nie miała jeszcze id, gdy ją otwierano.
                k.open = otwarte.indexOf(k.dataset.okolicznosc) !== -1 || otwarte.indexOf(o.rodzaj) !== -1;
                para[0].appendChild(k);
            });
        });
        elDodaj.hidden = !stan.mozna_dodac_wlasna;
        pokazAktywna();
        // Karty powstały od nowa — trwające szukanie musi je znów przefiltrować.
        konfigurator.odswiezSzukanie();
    }

    elDodaj.dataset.szukaj = elDodaj.textContent + " " + SLOWA.wlasna + " " + OPISY.wlasna;
    elDodaj.addEventListener("click", function () {
        elDodaj.hidden = true;
        var k = karta({
            id: null, rodzaj: "wlasna", tytul: "Własna", nazwa: "", wlaczona: true, poczatek: "",
            koniec: "", komunikat: "", komunikat_en: "", grafika_url: "", mozna_zmienic: true,
        });
        k.open = true;
        elWlasne.appendChild(k);
        k.querySelector("[name=nazwa]").focus();
    });

    // W pozostałych krokach podgląd pokazuje stronę bez wybranej tu nakładki.
    document.addEventListener("bpp-konfigurator-krok", function (ev) {
        if (ev.detail !== "okolicznosci" && podgladana) ustawPodglad("");
    });

    pokaz();
})();
