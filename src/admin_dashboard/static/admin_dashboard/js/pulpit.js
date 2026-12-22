/**
 * Pulpit panelu /admin/ (admin/index.html): odświeżanie „Ostatnich logowań”,
 * filtrowanie listy aplikacji i modeli, rotacja porad BHP w nagłówku.
 *
 * Dawniej skrypt inline w admin/index.html (ostra CSP, docs/deweloper/csp.md).
 */
// „Ostatnie logowania” co 30 s, tylko gdy karta jest widoczna. Zamiast
// `every 30s[document.visibilityState === 'visible']` w hx-trigger:
// filtr zdarzenia htmx wykonuje przez Function(), czego CSP bez
// 'unsafe-eval' nie wpuści.
setInterval(function() {
    var panel = document.getElementById('recent-logins');
    if (panel && window.htmx && document.visibilityState === 'visible') {
        window.htmx.trigger(panel, 'odswiez-logowania');
    }
}, 30000);
(function($) {
    $(document).ready(function() {
        // Search functionality for apps/models
        $('#app-list-search').on('input', function() {
            const searchTerm = $(this).val().toLowerCase();

            if (searchTerm === '') {
                $('.app-item').removeClass('app-hidden');
                $('.model-item').show();
                return;
            }

            $('.app-item').each(function() {
                const $app = $(this);
                const appName = $app.data('app-name');
                let hasVisibleModels = false;

                $app.find('.model-item').each(function() {
                    const $model = $(this);
                    const modelName = $model.data('model-name');

                    if (appName.includes(searchTerm) || modelName.includes(searchTerm)) {
                        $model.show();
                        hasVisibleModels = true;
                    } else {
                        $model.hide();
                    }
                });

                if (hasVisibleModels || appName.includes(searchTerm)) {
                    $app.removeClass('app-hidden');
                } else {
                    $app.addClass('app-hidden');
                }
            });
        });

        // BHP tips rotation
        const tips = [
            "💡 Rób 5-minutową przerwę co godzinę - Twoje oczy i mózg będą wdzięczne!",
            "🤲 Rozciągnij dłonie i nadgarstki - połóż dłonie płasko i delikatnie naciśnij.",
            "👀 Zastosuj zasadę 20-20-20: co 20 minut patrz na obiekt oddalony o ok. 6 metrów przez 20 sekund.",
            "🏃 Wstań i przejdź się kilka kroków - aktywizuj krążenie!",
            "🔐 Zawsze blokuj komputer wychodząc z miejsca pracy - bezpieczeństwo to podstawa.",
            "🖥️ Górna krawędź monitora powinna być na poziomie oczu lub nieco niżej.",
            "⌨️ Trzymaj nadgarstki w neutralnej pozycji podczas pisania.",
            "🪑 Stopy powinny płasko stać na podłodze - użyj podnóżka jeśli potrzeba.",
            "🔄 Co 30 minut zmień pozycję ciała - ruch to życie!",
            "🔆 Ustaw jasność monitora odpowiednio do oświetlenia pomieszczenia.",
            "📱 Nie trzymaj telefonu między uchem a ramieniem - użyj słuchawek.",
            "🧘 Rozluźnij ramiona - nie napinaj ich podczas pracy.",
            "🔑 Używaj silnych, unikalnych haseł.",
            "🤸 Wykonaj proste ćwiczenia rozciągające szyję - lekko pochyl głowę w każdą stronę.",
            "📧 Nie klikaj w podejrzane linki w e-mailach - sprawdź nadawcę!",
            "👁️ Mrugaj często - podczas pracy przy komputerze mrugamy 3x rzadziej!",
            "📊 Rób backup ważnych danych - lepiej dmuchać na zimne!",
            "⚡ Regularnie aktualizuj oprogramowanie - bezpieczeństwo przede wszystkim!"
        ];

        let currentTipIndex = 0;
        const messageElement = $('#welcome-message');

        function showNextTip() {
            // Fade out
            messageElement.addClass('fade-out');

            setTimeout(function() {
                // Change text
                messageElement.text(tips[currentTipIndex]);
                currentTipIndex = (currentTipIndex + 1) % tips.length;

                // Fade in
                messageElement.removeClass('fade-out').addClass('fade-in');
            }, 1500);
        }

        // Start cycling after 15 seconds
        setTimeout(function() {
            showNextTip();
            // Then show a new tip every 15 seconds
            setInterval(showNextTip, 15000);
        }, 15000);
    });
})(django.jQuery || grp.jQuery);
