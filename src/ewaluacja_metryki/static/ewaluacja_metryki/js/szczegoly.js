/**
 * Szczegóły metryki autora (szczegoly.html): kółko wykorzystania slotów
 * i przewinięcie do kotwicy z poprawką na przyklejony nagłówek.
 * Dawniej skrypt inline.
 */
$(document).ready(function() {
    console.log('Initializing circular progress gauge for detail page...');

    var percentage = parseFloat($('.circle-progress-detail').data('value')) || 0;

    // Function to choose gradient based on utilization percentage
    function getGradientForPercentage(percentage) {
        if (percentage >= 90) {
            return ["#4CAF50", "#8BC34A"];  // Green gradient for high values
        } else if (percentage >= 70) {
            return ["#FFC107", "#FF9800"];  // Yellow/orange gradient for medium values
        } else if (percentage >= 50) {
            return ["#FF9800", "#FF5722"];  // Orange gradient
        } else {
            return ["#f44336", "#e91e63"];  // Red gradient for low values
        }
    }

    var gradient = getGradientForPercentage(percentage);

    $('.circle-progress-detail').circleProgress({
        value: percentage / 100,
        size: 150,
        thickness: 15,
        animation: { duration: 1200, easing: "circleProgressEasing" },
        fill: {
            gradient: gradient
        }
    }).on('circle-animation-progress', function(event, progress, stepValue) {
        $('.progress-percentage-detail').text(Math.round(stepValue * 100) + '%');
    });

    console.log('Circular progress gauge initialized with ' + percentage + '%');

    // Handle scroll to anchor with offset
    if (window.location.hash) {
        var hash = window.location.hash;
        if ($(hash).length > 0) {
            setTimeout(function() {
                var targetOffset = $(hash).offset().top - 200;
                $('html, body').animate({
                    scrollTop: targetOffset
                }, 800);
            }, 100);
        }
    }
});
