// Moduł redagowania: zgodność edytora kadru z Grappelli.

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
