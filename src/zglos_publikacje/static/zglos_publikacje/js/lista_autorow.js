// Krok „Autorzy” kreatora zgłoszeń: numerowana lista autorów.
//
// Każdy wiersz to jedna osoba, jednego z dwóch rodzajów: autor z bazy BPP
// (wyszukiwarka, jednostka, dyscyplina) albo autor spoza bazy (imiona,
// nazwisko, ORCID, afiliacja). Rodzaj trzyma ukryte pole ``rodzaj``, a klasa
// ``wiersz-autora--bpp`` / ``--spoza`` decyduje, które pola i którą plakietkę
// widać. Serwer pomija pola drugiego rodzaju, więc po przełączeniu nie trzeba
// ich czyścić (powrót przywraca wpisane wartości).
//
// Lista z pliku PDF: wiersze z pliku są tylko do odczytu (pilnuje tego
// serwer); osobę spoza bazy można wskazać w bazie („To autor z uczelni”),
// a pod listą dopisać autorów z bazy.
(function ($) {
    var skrypt = document.currentScript;
    var prefix = skrypt.getAttribute('data-prefix');
    var $lista = $('#lista-autorow');

    var pole = function ($wiersz, nazwa) {
        return $wiersz.find(':input[name="' + $wiersz.data('prefix') + '-' + nazwa + '"]');
    };

    var ustawRodzaj = function ($wiersz, rodzaj) {
        $wiersz
            .toggleClass('wiersz-autora--bpp', rodzaj === 'bpp')
            .toggleClass('wiersz-autora--spoza', rodzaj === 'spoza');
        pole($wiersz, 'rodzaj').val(rodzaj);
        if (rodzaj === 'spoza') {
            pole($wiersz, 'imiona').trigger('focus');
        } else {
            var $autor = pole($wiersz, 'autor');
            if ($autor.data('select2')) {
                $autor.select2('open');
                // Osoba z pliku: wyszukiwarka od razu szuka jej nazwiska.
                var szukaj = $wiersz.data('szukaj');
                if (szukaj)
                    $('.select2-container--open .select2-search__field')
                        .val(szukaj).trigger('input');
            }
        }
    };

    var usun = function ($wiersz) {
        var $usun = pole($wiersz, 'DELETE');
        if ($usun.length) {
            $usun.prop('checked', true);
            $wiersz.addClass('wiersz-autora--usuniety').hide();
        } else {
            $wiersz.remove();
        }
    };

    $lista.on('click', '.przelacz-na-spoza-bpp', function (e) {
        e.preventDefault();
        ustawRodzaj($(this).closest('.wiersz-autora'), 'spoza');
    });
    $lista.on('click', '.przelacz-na-bpp', function (e) {
        e.preventDefault();
        ustawRodzaj($(this).closest('.wiersz-autora'), 'bpp');
    });
    $lista.on('click', '.usun-autora', function (e) {
        e.preventDefault();
        usun($(this).closest('.wiersz-autora'));
    });

    // Wiersz oznaczony do usunięcia (np. po błędzie walidacji) — schowany.
    $lista.find('.wiersz-autora').each(function () {
        if (pole($(this), 'DELETE').prop('checked'))
            $(this).addClass('wiersz-autora--usuniety').hide();
    });

    var dodajWiersz = function (rodzaj) {
        var $suma = $('#id_' + prefix + '-TOTAL_FORMS');
        var nr = parseInt($suma.val(), 10);
        var html = $('#szablon-wiersza-autora').html().replace(/__prefix__/g, nr);
        var $wiersz = $($.parseHTML($.trim(html)));
        pole($wiersz, 'rok').val($('#id_rok').val());
        $lista.append($wiersz);
        $suma.val(nr + 1);
        ustawRodzaj($wiersz, rodzaj);
        return $wiersz;
    };

    $('#dodaj-autora-z-bazy').on('click', function () {
        dodajWiersz('bpp');
    });
    $('#dodaj-autora-spoza-bazy').on('click', function () {
        dodajWiersz('spoza');
    });
}(jQuery));
