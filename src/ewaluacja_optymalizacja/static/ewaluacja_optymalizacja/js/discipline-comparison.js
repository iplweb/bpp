/**
 * Porównanie dyscyplin: wykresy Plotly (sloty, punkty, LOW-MONO).
 * Dawniej skrypt inline.
 */
// Polski locale; bez przycisku "Upload to Cloud" (plotly.js 4.x wysyła wykres na cloud.plotly.com)
Plotly.setPlotConfig({locale: 'pl', showSendToCloud: false});

// Dane z {{ wykresy|json_script:"porownanie-dyscyplin-wykresy" }}
const wykresy = JSON.parse(
    document.getElementById('porownanie-dyscyplin-wykresy').textContent
);
const disciplines = wykresy.dyscypliny;
const nSlotsPercentages = wykresy.n_slots_pct;
const nonNPercentages = wykresy.non_n_slots_pct;
const lowMonoPercentages = wykresy.low_mono_pct;
const nPoints = wykresy.n_points;
const nonNPoints = wykresy.non_n_points;

// === Wykres 1: Rozkład procentowy slotów i LOW-MONO (stackowany) ===
(function() {
    var trace1 = {
        x: disciplines,
        y: nSlotsPercentages,
        name: '% slotów w liczbie N',
        type: 'bar',
        marker: {
            color: 'rgba(46, 204, 113, 0.7)',
            line: {
                color: 'rgba(46, 204, 113, 1)',
                width: 1
            }
        },
        text: nSlotsPercentages.map(v => v.toFixed(1) + '%'),
        textposition: 'auto',
        hovertemplate: '%{y:.1f}%<extra></extra>'
    };

    var trace2 = {
        x: disciplines,
        y: nonNPercentages,
        name: '% slotów poza liczbą N',
        type: 'bar',
        marker: {
            color: 'rgba(155, 89, 182, 0.7)',
            line: {
                color: 'rgba(155, 89, 182, 1)',
                width: 1
            }
        },
        text: nonNPercentages.map(v => v.toFixed(1) + '%'),
        textposition: 'auto',
        hovertemplate: '%{y:.1f}%<extra></extra>'
    };


    var layout = {
        barmode: 'stack',
        yaxis: {
            title: {text: 'Procent'},
            ticksuffix: '%',
            range: [0, 100]
        },
        xaxis: {
            title: {text: 'Dyscypliny'}
        },
        showlegend: true,
        legend: {
            orientation: 'h',
            y: -0.2
        },
        margin: {
            t: 30,
            b: 100
        },
        shapes: [
            // Czerwona linia na 80%
            {
                type: 'line',
                x0: -0.5,
                x1: disciplines.length - 0.5,
                y0: 80,
                y1: 80,
                line: {
                    color: 'rgb(255, 0, 0)',
                    width: 4
                }
            }
        ],
        annotations: [
            {
                x: disciplines.length - 0.5,
                y: 80,
                xref: 'x',
                yref: 'y',
                text: '20%',
                showarrow: false,
                xanchor: 'right',
                yanchor: 'bottom',
                bgcolor: 'rgba(255, 0, 0, 0.9)',
                bordercolor: 'rgb(255, 0, 0)',
                font: {
                    color: 'white',
                    size: 12
                },
                borderpad: 4
            }
        ]
    };

    var config = {
        responsive: true,
        displayModeBar: false
    };

    Plotly.newPlot('comparisonChart', [trace1, trace2], layout, config);
})();

// === Wykres 2: Punkty według autorów (stackowany) ===
(function() {
    var trace1 = {
        x: disciplines,
        y: nPoints,
        name: 'Punkty od autorów w liczbie N',
        type: 'bar',
        marker: {
            color: 'rgba(46, 204, 113, 0.7)',
            line: {
                color: 'rgba(46, 204, 113, 1)',
                width: 1
            }
        },
        text: nPoints.map(v => v.toFixed(1)),
        textposition: 'auto',
        hovertemplate: '%{y:.1f} pkt<extra></extra>'
    };

    var trace2 = {
        x: disciplines,
        y: nonNPoints,
        name: 'Punkty od autorów poza liczbą N',
        type: 'bar',
        marker: {
            color: 'rgba(231, 76, 60, 0.7)',
            line: {
                color: 'rgba(231, 76, 60, 1)',
                width: 1
            }
        },
        text: nonNPoints.map(v => v.toFixed(1)),
        textposition: 'auto',
        hovertemplate: '%{y:.1f} pkt<extra></extra>'
    };

    var layout = {
        barmode: 'stack',
        yaxis: {
            title: {text: 'Punkty'},
            tickformat: ',.0f'
        },
        xaxis: {
            title: {text: 'Dyscypliny'}
        },
        showlegend: true,
        legend: {
            orientation: 'h',
            y: -0.2
        },
        margin: {
            t: 30,
            b: 100
        },
        hovermode: 'x unified'
    };

    var config = {
        responsive: true,
        displayModeBar: false
    };

    Plotly.newPlot('pointsChart', [trace1, trace2], layout, config);
})();

// === Wykres 3: Procent LOW-MONO ===
(function() {
    var trace = {
        x: disciplines,
        y: lowMonoPercentages,
        name: '% LOW-MONO',
        type: 'bar',
        marker: {
            color: 'rgba(241, 196, 15, 0.7)',
            line: {
                color: 'rgba(241, 196, 15, 1)',
                width: 1
            }
        },
        text: lowMonoPercentages.map(v => v.toFixed(1) + '%'),
        textposition: 'auto',
        hovertemplate: '%{y:.1f}%<extra></extra>'
    };

    var layout = {
        yaxis: {
            title: {text: 'Procent publikacji LOW-MONO'},
            ticksuffix: '%',
            range: [0, 50]
        },
        xaxis: {
            title: {text: 'Dyscypliny'}
        },
        showlegend: false,
        margin: {
            t: 30,
            b: 100
        },
        shapes: [
            // Czerwona linia na 20%
            {
                type: 'line',
                x0: -0.5,
                x1: disciplines.length - 0.5,
                y0: 20,
                y1: 20,
                line: {
                    color: 'rgb(255, 0, 0)',
                    width: 4
                }
            }
        ],
        annotations: [
            {
                x: disciplines.length - 0.5,
                y: 20,
                xref: 'x',
                yref: 'y',
                text: '20%',
                showarrow: false,
                xanchor: 'right',
                yanchor: 'bottom',
                bgcolor: 'rgba(255, 0, 0, 0.9)',
                bordercolor: 'rgb(255, 0, 0)',
                font: {
                    color: 'white',
                    size: 12
                },
                borderpad: 4
            }
        ]
    };

    var config = {
        responsive: true,
        displayModeBar: false
    };

    Plotly.newPlot('lowMonoChart', [trace], layout, config);
})();

// Make charts responsive on window resize
window.addEventListener('resize', function() {
    Plotly.Plots.resize('comparisonChart');
    Plotly.Plots.resize('pointsChart');
    Plotly.Plots.resize('lowMonoChart');
});
