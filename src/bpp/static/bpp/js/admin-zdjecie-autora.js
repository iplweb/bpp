// Moduł redagowania: ponowne kadrowanie ZAPISANEGO zdjęcia autora.
//
// Wstawia zapisany plik do pola wyboru pliku, jakby wgrano go od nowa —
// dalej działa zwykły edytor kadru (kadrowanie-zdjecia.js), a serwer
// przetwarza zdjęcie tą samą ścieżką co świeżo wgrane.

function nazwaZAdresu(adres) {
    const sciezka = adres.split(/[?#]/)[0];
    return decodeURIComponent(sciezka.split("/").pop()) || "zdjecie.webp";
}

async function wstawZapisane(przycisk, pole, komunikat) {
    komunikat.hidden = true;
    przycisk.disabled = true;
    try {
        const odpowiedz = await fetch(przycisk.dataset.adres);
        if (!odpowiedz.ok) throw new Error(`HTTP ${odpowiedz.status}`);
        const dane = await odpowiedz.blob();
        const plik = new File([dane], nazwaZAdresu(przycisk.dataset.adres), {
            type: dane.type,
        });
        const schowek = new DataTransfer();
        schowek.items.add(plik);
        pole.files = schowek.files;
        pole.dispatchEvent(new Event("change", { bubbles: true }));
    } catch (blad) {
        console.error("Nie udało się wczytać zapisanego zdjęcia", blad);
        komunikat.textContent =
            "Nie udało się wczytać zapisanego zdjęcia. Wgraj plik ponownie.";
        komunikat.hidden = false;
    } finally {
        przycisk.disabled = false;
    }
}

function inicjuj() {
    document.querySelectorAll("[data-zdjecie-kadruj]").forEach((przycisk) => {
        const pole = document.getElementById(przycisk.dataset.plik);
        const komunikat = przycisk
            .closest(".bpp-zdjecie")
            .querySelector("[data-zdjecie-komunikat]");
        przycisk.hidden = false;
        przycisk.addEventListener("click", () =>
            wstawZapisane(przycisk, pole, komunikat),
        );
    });
}

// Grappelli (``cleanInputTypes``, po DOMContentLoaded) zamienia pola HTML5,
// w tym suwak powiększenia, na zwykłe pola tekstowe.
function przywrocSuwaki() {
    document
        .querySelectorAll(".bpp-zdjecie [data-kadrowanie-zoom]")
        .forEach((suwak) => {
            suwak.type = "range";
        });
}

if (document.readyState === "complete") {
    przywrocSuwaki();
} else {
    window.addEventListener("load", () => setTimeout(przywrocSuwaki));
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", inicjuj);
} else {
    inicjuj();
}
