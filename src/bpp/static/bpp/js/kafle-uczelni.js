/*
 * Strona główna (browse/uczelnia.html): efekt kafli pod kursorem.
 */
// Efekt kafli pod kursorem (motyw z konfiguratora: „Światło za
// kursorem” / „Przestrzenny”): położenie myszy i przechył jako zmienne
// CSS. Bez efektu w motywie zmienne nic nie zmieniają.
document.querySelectorAll(".browse-tile").forEach(function (link) {
    var kafel = link.querySelector(".uczelnia__tile");
    if (!kafel) return;
    link.addEventListener("pointermove", function (e) {
        if (e.pointerType !== "mouse") return;
        var r = kafel.getBoundingClientRect();
        var x = (e.clientX - r.left) / r.width;
        var y = (e.clientY - r.top) / r.height;
        kafel.style.setProperty("--mx", (x * 100).toFixed(1) + "%");
        kafel.style.setProperty("--my", (y * 100).toFixed(1) + "%");
        kafel.style.setProperty("--rx", ((x - 0.5) * 16).toFixed(2) + "deg");
        kafel.style.setProperty("--ry", ((0.5 - y) * 16).toFixed(2) + "deg");
    });
    link.addEventListener("pointerleave", function () {
        kafel.style.setProperty("--rx", "0deg");
        kafel.style.setProperty("--ry", "0deg");
    });
});
