// Edycja profilu autora: wybór kwadratowego kadru wgrywanego zdjęcia.
//
// Przeglądarka NIE przycina pliku — wysyła oryginał i kadr „x,y,bok,obrot”
// w ukrytym polu, a wycina serwer (bpp/util/obrazy.py, klasa Kadr). Współrzędne
// są w pikselach obrazu po korekcie EXIF (tak wczytuje go <img>) i po obrocie.
// Puste pole = kadr automatyczny (centralny).

// Najmniejszy wycinek, jaki można wybrać (px źródła). Poniżej zdjęcie po
// przeskalowaniu do 400 px robi się nieostre.
export const MIN_BOK = 200;
// Krok strzałek / przycisków jako ułamek boku kadru.
const KROK = 0.05;
const KROK_ZOOMU = 5;

const RUCHY = {
    // Przesuwamy ZDJĘCIE pod nieruchomą ramką, więc kadr jedzie odwrotnie.
    lewo: [1, 0],
    prawo: [-1, 0],
    gora: [0, 1],
    dol: [0, -1],
};
const KLAWISZE = {
    ArrowLeft: "lewo",
    ArrowRight: "prawo",
    ArrowUp: "gora",
    ArrowDown: "dol",
};

function ogranicz(wartosc, min, max) {
    return Math.min(Math.max(wartosc, min), max);
}

export function wymiaryPoObrocie(szerokosc, wysokosc, obrot) {
    return obrot % 180 === 0 ? [szerokosc, wysokosc] : [wysokosc, szerokosc];
}

export function zakresBoku(szerokosc, wysokosc) {
    const max = Math.min(szerokosc, wysokosc);
    return { min: Math.min(MIN_BOK, max), max };
}

// Suwak 0..100 → bok kadru; skala wykładnicza, żeby zoom był równomierny.
export function bokZeSuwaka(suwak, { min, max }) {
    return max * Math.pow(min / max, suwak / 100);
}

export function kadrCentralny(szerokosc, wysokosc, obrot = 0) {
    const [w, h] = wymiaryPoObrocie(szerokosc, wysokosc, obrot);
    const bok = Math.min(w, h);
    return { x: (w - bok) / 2, y: (h - bok) / 2, bok, obrot };
}

// Kadr zawsze mieści się w zdjęciu.
export function dosun(kadr, szerokosc, wysokosc) {
    const [w, h] = wymiaryPoObrocie(szerokosc, wysokosc, kadr.obrot);
    return {
        ...kadr,
        x: ogranicz(kadr.x, 0, w - kadr.bok),
        y: ogranicz(kadr.y, 0, h - kadr.bok),
    };
}

// Zmiana powiększenia ze stałym środkiem kadru.
export function zmienBok(kadr, bok, szerokosc, wysokosc) {
    const delta = (kadr.bok - bok) / 2;
    return dosun(
        { ...kadr, bok, x: kadr.x + delta, y: kadr.y + delta },
        szerokosc,
        wysokosc,
    );
}

// Obrót o 90° zgodnie z zegarem: środek kadru zostaje na tym samym miejscu
// zdjęcia, bok bez zmian.
export function obroc(kadr, szerokosc, wysokosc) {
    const [, h] = wymiaryPoObrocie(szerokosc, wysokosc, kadr.obrot);
    return {
        bok: kadr.bok,
        x: h - kadr.y - kadr.bok,
        y: kadr.x,
        obrot: (kadr.obrot + 90) % 360,
    };
}

// Kadr zapisany w bazie („x,y,bok,obrot”); pusty lub niepasujący do zdjęcia
// → kadr centralny.
export function odczytajKadr(tekst, szerokosc, wysokosc) {
    const [x, y, bok, obrot] = (tekst || "").split(",").map(Number);
    const { max } = zakresBoku(szerokosc, wysokosc);
    if (!(bok > 0) || ![0, 90, 180, 270].includes(obrot)) {
        return kadrCentralny(szerokosc, wysokosc);
    }
    return dosun(
        { x: x || 0, y: y || 0, bok: Math.min(bok, max), obrot },
        szerokosc,
        wysokosc,
    );
}

// Odwrotność bokZeSuwaka (do ustawienia suwaka przy odczytanym kadrze).
export function suwakZBoku(bok, { min, max }) {
    if (max <= min) return 0;
    return ogranicz((100 * Math.log(bok / max)) / Math.log(min / max), 0, 100);
}

export function zapiszKadr(kadr, szerokosc, wysokosc) {
    const [w, h] = wymiaryPoObrocie(szerokosc, wysokosc, kadr.obrot);
    const bok = Math.round(kadr.bok);
    const x = ogranicz(Math.round(kadr.x), 0, w - bok);
    const y = ogranicz(Math.round(kadr.y), 0, h - bok);
    return [x, y, bok, kadr.obrot].join(",");
}

function rysuj(scena, obraz, kadr) {
    const ctx = scena.getContext("2d");
    const [w, h] = wymiaryPoObrocie(
        obraz.naturalWidth,
        obraz.naturalHeight,
        kadr.obrot,
    );
    const skala = scena.width / kadr.bok;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, scena.width, scena.height);
    // Środek obróconego zdjęcia w układzie sceny.
    ctx.translate((w / 2 - kadr.x) * skala, (h / 2 - kadr.y) * skala);
    ctx.rotate((kadr.obrot * Math.PI) / 180);
    ctx.scale(skala, skala);
    ctx.drawImage(obraz, -obraz.naturalWidth / 2, -obraz.naturalHeight / 2);
}

export function inicjujKadrowanie(kontener) {
    const pole = document.getElementById(kontener.dataset.plik);
    const ukryte = document.getElementById(kontener.dataset.kadr);
    const znajdz = (nazwa) => kontener.querySelector(`[data-kadrowanie-${nazwa}]`);
    const edytor = znajdz("edytor");
    const scena = znajdz("scena");
    const zoom = znajdz("zoom");
    const komunikat = znajdz("komunikat");
    const tekst = znajdz("tekst");
    const recznie = znajdz("recznie");
    if (!pole || !ukryte || !edytor || !scena) return;
    // Opcjonalny podgląd gdzieś na stronie: <canvas data-kadrowanie-podglad="id
    // pola pliku"> i obok niego obecne zdjęcie (data-kadrowanie-obecne).
    const podglad = document.querySelector(
        `[data-kadrowanie-podglad="${pole.id}"]`,
    );
    const obecne = podglad?.parentElement.querySelector(
        "[data-kadrowanie-obecne]",
    );

    let obraz = null;
    let kadr = null;
    let adres = null;
    // Edytujemy zdjęcie zapisane na serwerze, a nie świeżo wybrany plik.
    let zapisane = false;
    const przyciskZapisane = document.querySelector(
        `[data-kadrowanie-zapisane="${pole.id}"]`,
    );

    const wymiary = () => [obraz.naturalWidth, obraz.naturalHeight];

    function pokazPodglad(nowy) {
        if (!podglad) return;
        if (nowy) rysuj(podglad, obraz, nowy);
        podglad.hidden = !nowy;
        if (obecne) obecne.hidden = Boolean(nowy);
    }

    // Ukryte pole nie zgłasza zmian samo — a strona pilnuje niezapisanych.
    function oznaczZmiane() {
        ukryte.dispatchEvent(new Event("change", { bubbles: true }));
    }

    function ustaw(nowy) {
        kadr = nowy;
        ukryte.value = zapiszKadr(kadr, ...wymiary());
        rysuj(scena, obraz, kadr);
        pokazPodglad(kadr);
        oznaczZmiane();
    }

    function pokazKomunikat(tresc, moznaRecznie) {
        tekst.textContent = tresc;
        recznie.hidden = !moznaRecznie;
        komunikat.hidden = false;
        edytor.hidden = true;
        const centralny = obraz ? kadrCentralny(...wymiary()) : null;
        // Bez kadru serwer przytnie nowy plik do środka. Dla zapisanego zdjęcia
        // puste pole znaczy „bez zmian”, więc wysyłamy kadr centralny wprost.
        ukryte.value =
            zapisane && centralny ? zapiszKadr(centralny, ...wymiary()) : "";
        pokazPodglad(centralny);
    }

    function pokazEdytor(poczatkowy = null) {
        komunikat.hidden = true;
        edytor.hidden = false;
        const start = poczatkowy || kadrCentralny(...wymiary());
        zoom.value = String(suwakZBoku(start.bok, zakresBoku(...wymiary())));
        ustaw(start);
    }

    function wyczysc() {
        obraz = null;
        kadr = null;
        zapisane = false;
        ukryte.value = "";
        edytor.hidden = true;
        komunikat.hidden = true;
        pokazPodglad(null);
        if (adres) URL.revokeObjectURL(adres);
        adres = null;
    }

    function wczytaj() {
        wyczysc();
        const plik = pole.files && pole.files[0];
        if (!plik) return;
        const moj = URL.createObjectURL(plik);
        adres = moj;
        const nowy = new Image();
        nowy.onload = () => {
            // W międzyczasie wybrano inny plik — ten już nas nie interesuje.
            if (adres !== moj) return;
            obraz = nowy;
            pokazEdytor();
        };
        nowy.onerror = () => {
            if (adres !== moj) return;
            pokazKomunikat(
                "Przeglądarka nie potrafi pokazać tego pliku. Jeśli to zdjęcie, " +
                    "zostanie przycięte automatycznie — do środka.",
                false,
            );
        };
        nowy.src = moj;
    }

    // Oryginał (albo, gdy go nie ma, zapisany kwadrat) z serwera.
    function wczytajZapisane() {
        pole.value = "";
        wyczysc();
        const moj = przyciskZapisane.dataset.adres;
        adres = moj;
        const nowy = new Image();
        nowy.onload = () => {
            if (adres !== moj) return;
            obraz = nowy;
            zapisane = true;
            pokazEdytor(
                odczytajKadr(przyciskZapisane.dataset.kadrZapisany, ...wymiary()),
            );
        };
        nowy.onerror = () => {
            if (adres !== moj) return;
            pokazKomunikat(
                "Nie udało się wczytać zapisanego zdjęcia. Wgraj plik ponownie.",
                false,
            );
        };
        nowy.src = moj;
    }

    function przesun(dx, dy) {
        if (!kadr) return;
        ustaw(
            dosun({ ...kadr, x: kadr.x + dx, y: kadr.y + dy }, ...wymiary()),
        );
    }

    function krok(ruch) {
        if (!kadr) return;
        const [kx, ky] = RUCHY[ruch];
        przesun(kx * KROK * kadr.bok, ky * KROK * kadr.bok);
    }

    function powieksz(suwak) {
        if (!kadr) return;
        zoom.value = String(ogranicz(suwak, 0, 100));
        const bok = bokZeSuwaka(Number(zoom.value), zakresBoku(...wymiary()));
        ustaw(zmienBok(kadr, bok, ...wymiary()));
    }

    pole.addEventListener("change", wczytaj);
    if (przyciskZapisane) {
        przyciskZapisane.hidden = false;
        przyciskZapisane.addEventListener("click", wczytajZapisane);
    }
    znajdz("anuluj")?.addEventListener("click", () => {
        pole.value = "";
        wyczysc();
        (przyciskZapisane || pole).focus();
    });
    zoom.addEventListener("input", () => powieksz(Number(zoom.value)));
    kontener.querySelectorAll("[data-ruch]").forEach((przycisk) => {
        przycisk.addEventListener("click", () => krok(przycisk.dataset.ruch));
    });
    znajdz("obrot").addEventListener("click", () => {
        if (kadr) ustaw(obroc(kadr, ...wymiary()));
    });
    znajdz("automat").addEventListener("click", () => {
        pokazKomunikat(
            "Zdjęcie zostanie przycięte automatycznie — do środka.",
            true,
        );
        recznie.focus();
    });
    recznie.addEventListener("click", () => {
        if (!obraz) return;
        pokazEdytor();
        scena.focus();
    });

    scena.addEventListener("keydown", (zdarzenie) => {
        if (zdarzenie.ctrlKey || zdarzenie.metaKey || zdarzenie.altKey) return;
        const ruch = KLAWISZE[zdarzenie.key];
        if (ruch) krok(ruch);
        else if (zdarzenie.key === "+" || zdarzenie.key === "=") {
            powieksz(Number(zoom.value) + KROK_ZOOMU);
        } else if (zdarzenie.key === "-") {
            powieksz(Number(zoom.value) - KROK_ZOOMU);
        } else return;
        zdarzenie.preventDefault();
    });

    let ostatni = null;
    scena.addEventListener("pointerdown", (zdarzenie) => {
        if (!kadr || !zdarzenie.isPrimary) return;
        scena.setPointerCapture(zdarzenie.pointerId);
        ostatni = [zdarzenie.clientX, zdarzenie.clientY];
    });
    scena.addEventListener("pointermove", (zdarzenie) => {
        if (!kadr || !ostatni || !zdarzenie.isPrimary) return;
        const skala = kadr.bok / scena.getBoundingClientRect().width;
        przesun(
            (ostatni[0] - zdarzenie.clientX) * skala,
            (ostatni[1] - zdarzenie.clientY) * skala,
        );
        ostatni = [zdarzenie.clientX, zdarzenie.clientY];
    });
    const koniec = () => {
        ostatni = null;
    };
    scena.addEventListener("pointerup", koniec);
    scena.addEventListener("pointercancel", koniec);

    // Wartość z poprzedniego wysłania (błąd w innym polu) nie dotyczy żadnego
    // pliku; z kolei po odświeżeniu przeglądarka bywa, że pamięta plik.
    wczytaj();
}

function inicjujWszystkie() {
    document.querySelectorAll("[data-kadrowanie]").forEach(inicjujKadrowanie);
}

if (typeof document !== "undefined") {
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", inicjujWszystkie);
    } else {
        inicjujWszystkie();
    }
}
