// Przycisk dzielony „Edycja danych autora” na stronie autora
// (szablon: browse/_przycisk_edycji_autora.html).
//
// Strzałka otwiera menu: kliknięciem/dotknięciem, Enterem, Spacją albo
// strzałką w dół. W menu: strzałki góra/dół, Home/End; Esc zamyka i wraca
// na strzałkę, Tab zamyka. Kliknięcie obok menu też je zamyka.

export function inicjujPrzyciskEdycji(kontener) {
    const strzalka = kontener.querySelector(".edycja-autora__strzalka");
    const menu = kontener.querySelector(".edycja-autora__menu");
    if (!strzalka || !menu) return;

    const pozycje = () => Array.from(menu.querySelectorAll('[role="menuitem"]'));

    // Fokus na pozycję tylko przy otwarciu z klawiatury (jak w menu
    // WAI-ARIA); po kliknięciu myszą bez podświetlonej pozycji.
    function otworz(ktora = null) {
        menu.hidden = false;
        kontener.classList.add("edycja-autora--otwarte");
        strzalka.setAttribute("aria-expanded", "true");
        const lista = pozycje();
        if (ktora === "pierwsza" && lista.length) lista[0].focus();
        if (ktora === "ostatnia" && lista.length) lista[lista.length - 1].focus();
    }

    function zamknij(przywrocFokus) {
        if (menu.hidden) return;
        menu.hidden = true;
        kontener.classList.remove("edycja-autora--otwarte");
        strzalka.setAttribute("aria-expanded", "false");
        if (przywrocFokus) strzalka.focus();
    }

    strzalka.addEventListener("click", (zdarzenie) => {
        if (menu.hidden) {
            // detail === 0: „klik” wywołany Enterem/Spacją, nie myszą.
            otworz(zdarzenie.detail === 0 ? "pierwsza" : null);
        } else {
            zamknij(false);
        }
    });

    strzalka.addEventListener("keydown", (zdarzenie) => {
        if (zdarzenie.key === "ArrowDown") {
            zdarzenie.preventDefault();
            otworz("pierwsza");
        } else if (zdarzenie.key === "ArrowUp") {
            zdarzenie.preventDefault();
            otworz("ostatnia");
        } else if (zdarzenie.key === "Escape") {
            zamknij(true);
        }
    });

    menu.addEventListener("keydown", (zdarzenie) => {
        const lista = pozycje();
        const biezacy = lista.indexOf(document.activeElement);
        let cel = null;
        switch (zdarzenie.key) {
            case "ArrowDown":
                cel = lista[(biezacy + 1) % lista.length];
                break;
            case "ArrowUp":
                cel = lista[(biezacy - 1 + lista.length) % lista.length];
                break;
            case "Home":
                cel = lista[0];
                break;
            case "End":
                cel = lista[lista.length - 1];
                break;
            case "Escape":
                zdarzenie.preventDefault();
                zamknij(true);
                return;
            case "Tab":
                zamknij(false);
                return;
            default:
                return;
        }
        zdarzenie.preventDefault();
        if (cel) cel.focus();
    });

    // Wybór pozycji (link) — menu nie jest już potrzebne, także gdy link
    // otwiera się w nowej karcie.
    menu.addEventListener("click", (zdarzenie) => {
        if (zdarzenie.target.closest('[role="menuitem"]')) zamknij(false);
    });

    // Kliknięcie albo dotknięcie poza przyciskiem zamyka menu.
    document.addEventListener("click", (zdarzenie) => {
        if (!kontener.contains(zdarzenie.target)) zamknij(false);
    });
}

function inicjujWszystkie() {
    document
        .querySelectorAll("[data-edycja-autora]")
        .forEach((kontener) => inicjujPrzyciskEdycji(kontener));
}

if (typeof document !== "undefined") {
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", inicjujWszystkie);
    } else {
        inicjujWszystkie();
    }
}
