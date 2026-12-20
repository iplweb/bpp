// Moduł redagowania, Uczelnia → „Logo i nawigacja”: kadr logo na pasku menu
// i podgląd na jasnym i ciemnym pasku (FD#746).
//
// Przeglądarka NIE przycina pliku — zapisuje kadr w polu ``logo_kadr``
// („x,y,szerokość,wysokość”, ułamki 0–1 wymiarów logo), a logo na pasek
// przygotowuje serwer (bpp/util/logo_pasek.py). Podgląd pokazuje też
// ustawienia sąsiednich pól: usuwanie białego tła, kształt i wersję na
// ciemny pasek.

// Najmniejszy kadr (ułamek boku) — jak MIN_BOK_KADRU w logo_pasek.py.
export const MIN_BOK = 0.02;
// Piksel „biały” (tło): suma różnic kanałów od bieli — jak PROG_BIELI.
export const PROG_BIELI = 60;
// Piksel tła przy obcinaniu marginesów: przezroczysty albo prawie jak róg.
const PROG_TLA = 40;

const CALY = { x: 0, y: 0, szer: 1, wys: 1 };

function ogranicz(v, min, max) {
    return Math.min(Math.max(v, min), max);
}

export function odczytajKadr(tekst) {
    const liczby = (tekst || "").split(",").map(Number);
    if (liczby.length !== 4 || liczby.some((v) => !Number.isFinite(v))) {
        return { ...CALY };
    }
    return popraw({ x: liczby[0], y: liczby[1], szer: liczby[2], wys: liczby[3] });
}

// Kadr zawsze w obrazku i nie mniejszy niż MIN_BOK.
export function popraw(k) {
    const x = ogranicz(k.x, 0, 1 - MIN_BOK);
    const y = ogranicz(k.y, 0, 1 - MIN_BOK);
    return {
        x,
        y,
        szer: ogranicz(k.szer, MIN_BOK, 1 - x),
        wys: ogranicz(k.wys, MIN_BOK, 1 - y),
    };
}

export function czyCaly(k) {
    return k.x < 0.001 && k.y < 0.001 && k.szer > 0.999 && k.wys > 0.999;
}

function liczba(v) {
    return String(Math.round(v * 10000) / 10000);
}

// Pusty tekst = całe logo (bez pliku przyciętego na serwerze).
export function zapiszKadr(k) {
    if (czyCaly(k)) return "";
    return [k.x, k.y, k.szer, k.wys].map(liczba).join(",");
}

// Suwaki „obetnij z lewej/prawej/góry/dołu” (procenty) ↔ kadr.
export function zSuwakow({ lewo, prawo, gora, dol }) {
    let l = lewo / 100;
    let p = prawo / 100;
    let g = gora / 100;
    let d = dol / 100;
    // Suwaki nachodzą na siebie — zostaw co najmniej MIN_BOK.
    if (l + p > 1 - MIN_BOK) p = 1 - MIN_BOK - l;
    if (g + d > 1 - MIN_BOK) d = 1 - MIN_BOK - g;
    return popraw({ x: l, y: g, szer: 1 - l - p, wys: 1 - g - d });
}

export function naSuwaki(k) {
    return {
        lewo: k.x * 100,
        prawo: (1 - k.x - k.szer) * 100,
        gora: k.y * 100,
        dol: (1 - k.y - k.wys) * 100,
    };
}

// Prostokąt z dwóch punktów (przeciągnięcie myszą), ułamki 0–1.
export function zPrzeciagniecia(a, b) {
    const x = ogranicz(Math.min(a[0], b[0]), 0, 1);
    const y = ogranicz(Math.min(a[1], b[1]), 0, 1);
    const x2 = ogranicz(Math.max(a[0], b[0]), 0, 1);
    const y2 = ogranicz(Math.max(a[1], b[1]), 0, 1);
    return popraw({ x, y, szer: x2 - x, wys: y2 - y });
}

function czyBialy(dane, i) {
    return dane[i + 3] > 0 && 765 - dane[i] - dane[i + 1] - dane[i + 2] <= PROG_BIELI;
}

// Białe piksele połączone z krawędzią → przezroczyste (jak
// _usun_biale_tlo_bitmapy w logo_pasek.py). ``dane`` — RGBA, w miejscu.
export function usunBialeTlo(dane, szer, wys) {
    const widziane = new Uint8Array(szer * wys);
    const stos = [];
    const dodaj = (x, y) => {
        const n = y * szer + x;
        if (!widziane[n] && czyBialy(dane, n * 4)) {
            widziane[n] = 1;
            stos.push(n);
        }
    };
    for (let x = 0; x < szer; x++) {
        dodaj(x, 0);
        dodaj(x, wys - 1);
    }
    for (let y = 0; y < wys; y++) {
        dodaj(0, y);
        dodaj(szer - 1, y);
    }
    while (stos.length) {
        const n = stos.pop();
        dane[n * 4 + 3] = 0;
        const x = n % szer;
        const y = (n - x) / szer;
        if (x + 1 < szer) dodaj(x + 1, y);
        if (x > 0) dodaj(x - 1, y);
        if (y + 1 < wys) dodaj(x, y + 1);
        if (y > 0) dodaj(x, y - 1);
    }
}

// Najmniejszy prostokąt z treścią: tło to przezroczystość (gdy któryś róg
// jest przezroczysty), a inaczej kolor lewego górnego rogu. Ułamki 0–1;
// całe tło → całe logo.
export function marginesy(dane, szer, wys) {
    const rogi = [0, szer - 1, (wys - 1) * szer, wys * szer - 1].map((n) => n * 4);
    const przezroczyste = rogi.some((i) => dane[i + 3] < 16);
    const tlo = [dane[0], dane[1], dane[2], dane[3]];
    const czyTlo = (i) => {
        if (dane[i + 3] < 16) return true;
        if (przezroczyste) return false;
        return (
            Math.abs(dane[i] - tlo[0]) +
                Math.abs(dane[i + 1] - tlo[1]) +
                Math.abs(dane[i + 2] - tlo[2]) <=
            PROG_TLA
        );
    };
    let minX = szer;
    let minY = wys;
    let maxX = -1;
    let maxY = -1;
    for (let y = 0; y < wys; y++) {
        for (let x = 0; x < szer; x++) {
            if (!czyTlo((y * szer + x) * 4)) {
                if (x < minX) minX = x;
                if (x > maxX) maxX = x;
                if (y < minY) minY = y;
                if (y > maxY) maxY = y;
            }
        }
    }
    if (maxX < 0) return { ...CALY };
    return popraw({
        x: minX / szer,
        y: minY / wys,
        szer: (maxX + 1 - minX) / szer,
        wys: (maxY + 1 - minY) / wys,
    });
}

// Wymiary obrazka; SVG bez wymiarów (Firefox: 0×0) — jak przeglądarka
// domyślnie (300×150).
function wymiary(obraz) {
    return [obraz.naturalWidth || 300, obraz.naturalHeight || 150];
}

function inicjuj(kontener) {
    const znajdz = (nazwa) => kontener.querySelector(`[data-kadr-logo-${nazwa}]`);
    const pole = znajdz("pole");
    const edytor = znajdz("edytor");
    const brak = znajdz("brak");
    const scena = znajdz("scena");
    const komunikat = znajdz("komunikat");
    const uwagaSvg = znajdz("svg");
    const ciemneImg = znajdz("ciemne");
    const podglady = kontener.querySelectorAll("[data-kadr-logo-podglad]");
    const suwaki = kontener.querySelectorAll("[data-krawedz]");
    const formularz = kontener.closest("form");
    if (!pole || !edytor || !scena || !formularz) return;
    const element = (nazwa) => formularz.querySelector(`[name="${nazwa}"]`);
    const plikSvg = element("logo_svg");
    const plikWww = element("logo_www");
    const plikCiemne = element("logo_ciemne");
    const czyszczenie = (nazwa) => element(`${nazwa}-clear`);
    const bialeTlo = element("logo_usun_biale_tlo");
    const ramka = element("logo_ramka");
    const naCiemnym = element("logo_na_ciemnym_pasku");

    // Bez JS widać pole tekstowe; z edytorem wystarczy ukryte.
    pole.type = "hidden";
    // Grappelli (cleanInputTypes) zamienia suwaki na pola tekstowe.
    const przywrocSuwaki = () => suwaki.forEach((s) => (s.type = "range"));
    przywrocSuwaki();
    window.addEventListener("load", () => setTimeout(przywrocSuwaki));

    let kadr = odczytajKadr(pole.value);
    let obraz = null;
    let zrodlo = null; // adres obecnego źródła (do wykrycia zmiany)
    let adresObiektu = null;
    let start = null; // początek przeciągania

    // Logo na pasek: logo_svg, a bez niego logo_www — nowy plik ma
    // pierwszeństwo przed zapisanym, „Wyczyść” wyłącza zapisany.
    function wybierzZrodlo() {
        const kandydaci = [
            [plikSvg, kontener.dataset.adresSvg, "logo_svg"],
            [plikWww, kontener.dataset.adresWww, "logo_www"],
        ];
        for (const [input, zapisany, nazwa] of kandydaci) {
            const nowy = input && input.files && input.files[0];
            if (nowy) return { plik: nowy, svg: /svg/i.test(nowy.type) || /\.svg$/i.test(nowy.name) };
            const wyczysc = czyszczenie(nazwa);
            if (zapisany && !(wyczysc && wyczysc.checked)) {
                return { adres: zapisany, svg: /\.svg$/i.test(zapisany) };
            }
        }
        return null;
    }

    function ustawKomunikat(tekst) {
        komunikat.textContent = tekst || "";
    }

    function rysujScene() {
        if (!obraz) return;
        const [w, h] = wymiary(obraz);
        const skala = Math.min(scena.width / w, 320 / h);
        scena.height = Math.max(1, Math.round(h * skala));
        const ctx = scena.getContext("2d");
        const szer = w * skala;
        const ox = (scena.width - szer) / 2;
        ctx.clearRect(0, 0, scena.width, scena.height);
        ctx.drawImage(obraz, ox, 0, szer, scena.height);
        // Poza kadrem przyciemnienie, kadr w ramce.
        const kx = ox + kadr.x * szer;
        const ky = kadr.y * scena.height;
        const kw = kadr.szer * szer;
        const kh = kadr.wys * scena.height;
        ctx.fillStyle = "rgba(0, 0, 0, 0.55)";
        ctx.beginPath();
        ctx.rect(0, 0, scena.width, scena.height);
        ctx.rect(kx, ky, kw, kh);
        ctx.fill("evenodd");
        ctx.strokeStyle = "#ff9800";
        ctx.lineWidth = 2;
        ctx.strokeRect(kx, ky, kw, kh);
        scena.dataset.ox = String(ox);
        scena.dataset.szer = String(szer);
    }

    // Wycinek logo (jak na serwerze) na płótnie podglądu o wysokości 56 px
    // (pasek ma 28 px; 2× na ekrany o dużej gęstości pikseli).
    function rysujPodglad(plotno) {
        const [w, h] = wymiary(obraz);
        const sx = kadr.x * w;
        const sy = kadr.y * h;
        const sw = kadr.szer * w;
        const sh = kadr.wys * h;
        plotno.height = 56;
        plotno.width = Math.max(1, Math.round((56 * sw) / sh));
        const ctx = plotno.getContext("2d");
        ctx.clearRect(0, 0, plotno.width, plotno.height);
        ctx.drawImage(obraz, sx, sy, sw, sh, 0, 0, plotno.width, plotno.height);
        if (bialeTlo && bialeTlo.checked) {
            try {
                const dane = ctx.getImageData(0, 0, plotno.width, plotno.height);
                usunBialeTlo(dane.data, plotno.width, plotno.height);
                ctx.putImageData(dane, 0, 0);
            } catch (e) {
                if (e.name !== "SecurityError") throw e;
                // Plik z innej domeny — podgląd bez usuwania tła.
            }
        }
    }

    function ustawKlasy(el, ciemny) {
        el.className = "bpp-kadr-logo__logo";
        if (ramka && ramka.value) el.classList.add(`bpp-kadr-logo__logo--ramka-${ramka.value}`);
        if (ciemny && naCiemnym && naCiemnym.value) {
            el.classList.add(`bpp-kadr-logo__logo--${naCiemnym.value}`);
        }
    }

    function adresCiemnego() {
        const nowy = plikCiemne && plikCiemne.files && plikCiemne.files[0];
        if (nowy) return URL.createObjectURL(nowy);
        const wyczysc = czyszczenie("logo_ciemne");
        if (kontener.dataset.adresCiemne && !(wyczysc && wyczysc.checked)) {
            return kontener.dataset.adresCiemne;
        }
        return "";
    }

    function odswiezPodglady() {
        if (!obraz) return;
        const ciemne = adresCiemnego();
        podglady.forEach((plotno) => {
            const ciemny = plotno.dataset.kadrLogoPodglad === "ciemny";
            rysujPodglad(plotno);
            ustawKlasy(plotno, ciemny);
            plotno.hidden = ciemny && Boolean(ciemne);
        });
        if (ciemneImg) {
            if (ciemneImg.dataset.adres !== ciemne) {
                if (ciemneImg.src.startsWith("blob:")) URL.revokeObjectURL(ciemneImg.src);
                ciemneImg.dataset.adres = ciemne;
                if (ciemne) ciemneImg.src = ciemne;
            }
            ustawKlasy(ciemneImg, false);
            ciemneImg.hidden = !ciemne;
        }
    }

    function pokazSuwaki() {
        const s = naSuwaki(kadr);
        suwaki.forEach((suwak) => {
            suwak.value = String(Math.round(s[suwak.dataset.krawedz] * 2) / 2);
        });
    }

    function ustaw(nowy, { suwakami = false } = {}) {
        kadr = popraw(nowy);
        const tekst = zapiszKadr(kadr);
        if (pole.value !== tekst) {
            pole.value = tekst;
            // Ukryte pole nie zgłasza zmian samo — strona pilnuje niezapisanych.
            pole.dispatchEvent(new Event("change", { bubbles: true }));
        }
        if (!suwakami) pokazSuwaki();
        rysujScene();
        odswiezPodglady();
    }

    function wczytaj(zmianaPrzezUzytkownika) {
        const wybor = wybierzZrodlo();
        const klucz = wybor ? wybor.adres || `plik:${wybor.plik.name}:${wybor.plik.size}` : null;
        if (zmianaPrzezUzytkownika && klucz !== zrodlo) {
            // Inny plik — stary kadr do niego nie pasuje.
            kadr = { ...CALY };
            pole.value = "";
        }
        zrodlo = klucz;
        if (adresObiektu) URL.revokeObjectURL(adresObiektu);
        adresObiektu = null;
        if (!wybor) {
            obraz = null;
            edytor.hidden = true;
            brak.hidden = false;
            return;
        }
        brak.hidden = true;
        uwagaSvg.hidden = !wybor.svg;
        const adres = wybor.plik ? URL.createObjectURL(wybor.plik) : wybor.adres;
        if (wybor.plik) adresObiektu = adres;
        const nowy = new Image();
        nowy.onload = () => {
            if (zrodlo !== klucz) return; // w międzyczasie inny plik
            obraz = nowy;
            edytor.hidden = false;
            ustawKomunikat("");
            ustaw(kadr);
        };
        nowy.onerror = () => {
            if (zrodlo !== klucz) return;
            obraz = null;
            edytor.hidden = false;
            ustawKomunikat("Przeglądarka nie potrafi pokazać tego pliku — kadru nie da się wybrać.");
        };
        nowy.src = adres;
    }

    suwaki.forEach((suwak) => {
        suwak.addEventListener("input", () => {
            const wartosci = {};
            suwaki.forEach((s) => (wartosci[s.dataset.krawedz] = Number(s.value)));
            ustaw(zSuwakow(wartosci), { suwakami: true });
        });
    });

    const punkt = (zdarzenie) => {
        const r = scena.getBoundingClientRect();
        const skala = scena.width / r.width;
        const ox = Number(scena.dataset.ox || 0);
        const szer = Number(scena.dataset.szer || scena.width);
        return [
            ((zdarzenie.clientX - r.left) * skala - ox) / szer,
            ((zdarzenie.clientY - r.top) * skala) / scena.height,
        ];
    };
    scena.addEventListener("pointerdown", (zdarzenie) => {
        if (!obraz || !zdarzenie.isPrimary) return;
        scena.setPointerCapture(zdarzenie.pointerId);
        start = punkt(zdarzenie);
    });
    scena.addEventListener("pointermove", (zdarzenie) => {
        if (!start || !zdarzenie.isPrimary) return;
        const koniec = punkt(zdarzenie);
        if (Math.abs(koniec[0] - start[0]) < MIN_BOK && Math.abs(koniec[1] - start[1]) < MIN_BOK) {
            return; // kliknięcie, nie przeciągnięcie
        }
        ustaw(zPrzeciagniecia(start, koniec));
    });
    const puscic = () => {
        start = null;
    };
    scena.addEventListener("pointerup", puscic);
    scena.addEventListener("pointercancel", puscic);

    znajdz("auto").addEventListener("click", () => {
        if (!obraz) return;
        const [w, h] = wymiary(obraz);
        const skala = Math.min(1, 800 / Math.max(w, h));
        const plotno = document.createElement("canvas");
        plotno.width = Math.max(1, Math.round(w * skala));
        plotno.height = Math.max(1, Math.round(h * skala));
        const ctx = plotno.getContext("2d");
        ctx.drawImage(obraz, 0, 0, plotno.width, plotno.height);
        try {
            const dane = ctx.getImageData(0, 0, plotno.width, plotno.height);
            ustaw(marginesy(dane.data, plotno.width, plotno.height));
            ustawKomunikat("Obcięto puste marginesy — popraw kadr, jeśli trzeba.");
        } catch (e) {
            if (e.name !== "SecurityError") throw e;
            ustawKomunikat("Przeglądarka nie pozwala odczytać tego pliku — wybierz kadr ręcznie.");
        }
    });
    znajdz("calosc").addEventListener("click", () => {
        ustaw({ ...CALY });
        ustawKomunikat("");
    });

    [plikSvg, plikWww, czyszczenie("logo_svg"), czyszczenie("logo_www")].forEach((el) => {
        if (el) el.addEventListener("change", () => wczytaj(true));
    });
    [plikCiemne, czyszczenie("logo_ciemne"), bialeTlo, ramka, naCiemnym].forEach((el) => {
        if (el) el.addEventListener("change", odswiezPodglady);
    });

    wczytaj(false);
}

function inicjujWszystkie() {
    document.querySelectorAll("[data-kadr-logo]").forEach(inicjuj);
}

if (typeof document !== "undefined") {
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", inicjujWszystkie);
    } else {
        inicjujWszystkie();
    }
}
