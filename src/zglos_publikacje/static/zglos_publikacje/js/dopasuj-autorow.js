/**
 * Dopasowanie autorów spoza BPP w zgłoszeniu publikacji: „➕ Dodaj jako nowego\n * autora” w oknie popup i odebranie nowego autora (dismissAddRelatedObjectPopup).
 *
 * Dawniej skrypt inline w admin/zglos_publikacje/zgloszenie_publikacji/dopasuj_autorow.html (ostra CSP, docs/deweloper/csp.md).
 */
(function () {
    // ➕ Dodaj jako nowego autora: formularz autora w oknie popup
    // (jak „+” przy polach w adminie). Po zapisie Django woła
    // ``opener.dismissAddRelatedObjectPopup`` — wpisujemy nowego
    // autora do pola wyszukiwarki wiersza, a gdy strona dotyczy
    // jednego wiersza, od razu zapisujemy dopasowanie.
    var formularz = document.querySelector(
        'fieldset[id^=dopasuj-wiersz]').closest('form');
    var zapiszOdRazu = formularz.dataset.zapiszOdRazu === "true";
    document.querySelectorAll('.dodaj-nowego-autora').forEach(function (a) {
        a.addEventListener('click', function (e) {
            e.preventDefault();
            var okno = window.open(
                a.href, a.dataset.pole,
                'height=800,width=1100,resizable=yes,scrollbars=yes'
            );
            if (okno) okno.focus();
        });
    });
    window.dismissAddRelatedObjectPopup = function (okno, id, nazwa) {
        var pole = document.getElementById(okno.name);
        okno.close();
        if (!pole) return;
        pole.appendChild(new Option(nazwa, id, true, true));
        var $ = window.django && django.jQuery || window.jQuery;
        if ($) $(pole).trigger('change');
        if (zapiszOdRazu) formularz.submit();
    };
})();
