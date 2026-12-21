/*
 * Komparator publikacji PBN — lista różnic.
 * Przeniesione ze skryptu inline (CSP bez 'unsafe-inline').
 */
// Powrót po „← ustaw”: przewiń do pracy, z poprawką na przyklejone paski.
document.addEventListener("DOMContentLoaded", function () {
    if (!location.hash.startsWith("#praca-")) { return; }
    var cel = document.getElementById(location.hash.slice(1));
    if (cel && window.bpp && window.bpp.scrollToVisible) {
        window.bpp.scrollToVisible(cel, {behavior: "instant"});
    }
});
