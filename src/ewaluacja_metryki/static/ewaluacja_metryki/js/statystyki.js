/**
 * Statystyki metryk ewaluacyjnych (statystyki.html): kółka wykorzystania
 * slotów (wartość z data-value). Dawniej skrypt inline.
 */
// Inicjalizacja Foundation
$(document).foundation();

// Inicjalizacja okrągłych pasków postępu
$(document).ready(function() {
    console.log('Initializing circular progress bars for statistics page...');

    // Funkcja pomocnicza do wyboru gradientu na podstawie procentu wykorzystania
    function getGradientForPercentage(percentage) {
        if (percentage >= 90) {
            return ["#4CAF50", "#8BC34A"];  // Zielony gradient dla wysokich wartości
        } else if (percentage >= 70) {
            return ["#FFC107", "#FF9800"];  // Żółty/pomarańczowy gradient dla średnich wartości
        } else if (percentage >= 50) {
            return ["#FF9800", "#FF5722"];  // Pomarańczowy gradient
        } else {
            return ["#f44336", "#e91e63"];  // Czerwony gradient dla niskich wartości
        }
    }

    // Inicjalizuj wszystkie paski postępu
    $('[class^="circle-progress-"]').each(function() {
        var $this = $(this);
        var percentage = parseFloat($this.data('value')) || 0;
        var gradient = getGradientForPercentage(percentage);

        $this.circleProgress({
            value: percentage / 100,
            size: 70,
            thickness: 6,
            animation: { duration: 1000, easing: "circleProgressEasing" },
            fill: {
                gradient: gradient
            }
        }).on('circle-animation-progress', function(event, progress, stepValue) {
            $(this).siblings('.progress-percentage').text(Math.round(stepValue * 100) + '%');
        });
    });

    console.log('Circular progress bars initialized.');
});
