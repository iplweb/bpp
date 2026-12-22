/**
 * Wyniki optymalizacji: wykresy Chart.js (punkty, sloty, LOW-MONO).
 * Dane z {{ chart_data|json_script:"run-detail-wykresy" }}. Dawniej skrypt
 * inline.
 */
const chartData = JSON.parse(
    document.getElementById('run-detail-wykresy').textContent
);

// Chart.js configuration
const chartConfig = {
    responsive: true,
    maintainAspectRatio: true,
    plugins: {
        legend: {
            position: 'bottom',
        }
    }
};

// Points distribution chart
const pointsCtx = document.getElementById('pointsChart').getContext('2d');
new Chart(pointsCtx, {
    type: 'doughnut',
    data: {
        labels: chartData.labels,
        datasets: [{
            data: chartData.points,
            backgroundColor: [
                'rgba(46, 204, 113, 0.8)',
                'rgba(155, 89, 182, 0.8)',
            ],
            borderColor: [
                'rgba(46, 204, 113, 1)',
                'rgba(155, 89, 182, 1)',
            ],
            borderWidth: 2
        }]
    },
    options: chartConfig
});

// Slots distribution chart
const slotsCtx = document.getElementById('slotsChart').getContext('2d');
new Chart(slotsCtx, {
    type: 'doughnut',
    data: {
        labels: chartData.labels,
        datasets: [{
            data: chartData.slots,
            backgroundColor: [
                'rgba(52, 152, 219, 0.8)',
                'rgba(231, 76, 60, 0.8)',
            ],
            borderColor: [
                'rgba(52, 152, 219, 1)',
                'rgba(231, 76, 60, 1)',
            ],
            borderWidth: 2
        }]
    },
    options: chartConfig
});

// LOW-MONO chart
const lowMonoCtx = document.getElementById('lowMonoChart').getContext('2d');
new Chart(lowMonoCtx, {
    type: 'pie',
    data: {
        labels: chartData.low_mono_data.labels,
        datasets: [{
            data: chartData.low_mono_data.values,
            backgroundColor: [
                'rgba(241, 196, 15, 0.8)',
                'rgba(149, 165, 166, 0.8)',
            ],
            borderColor: [
                'rgba(241, 196, 15, 1)',
                'rgba(149, 165, 166, 1)',
            ],
            borderWidth: 2
        }]
    },
    options: chartConfig
});
