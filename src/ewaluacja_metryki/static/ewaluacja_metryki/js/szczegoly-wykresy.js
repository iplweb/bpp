/**
 * Szczegóły metryki autora (szczegoly.html): wykresy Plotly. Dane z
 * json_script #metryki-chart-data i #metryki-year-aggregates
 * (MetrykaDetailView). Dawniej skrypt inline.
 */
// Polski locale; bez przycisku "Upload to Cloud" (plotly.js 4.x wysyła wykres na cloud.plotly.com)
Plotly.setPlotConfig({locale: 'pl', showSendToCloud: false});

$(document).ready(function() {
    // Prepare data from Django context
    var chartData = JSON.parse(
        document.getElementById('metryki-chart-data').textContent
    );
    var yearAggregates = JSON.parse(
        document.getElementById('metryki-year-aggregates').textContent
    );

    // === Wykres 1: Bąbelkowy czasowy ===
    (function initBubbleTimeChart() {
        var bubbleTrace = {
            x: chartData.map(d => d.rok),
            y: chartData.map(d => d.pkdaut),
            mode: 'markers',
            type: 'scatter',
            marker: {
                size: chartData.map(d => Math.max(8, Math.min(40, d.slot * 30))),
                color: chartData.map(d => d.is_nazbierana ? '#4CAF50' : '#9E9E9E'),
                opacity: 0.7,
                line: {
                    color: 'white',
                    width: 2
                }
            },
            text: chartData.map(d =>
                `<b>Rok:</b> ${d.rok}<br>` +
                `<b>PKDaut:</b> ${d.pkdaut.toFixed(2)}<br>` +
                `<b>Slot:</b> ${d.slot.toFixed(2)}<br>` +
                `<b>Status:</b> ${d.is_nazbierana ? 'Nazbierana' : 'Nie nazbierana'}<br>` +
                `<b>Tytuł:</b> ${d.tytul.substring(0, 60)}...`
            ),
            hovertemplate: '%{text}<extra></extra>',
            name: 'Publikacje'
        };

        var layout = {
            title: {
                text: 'Rozkład punktów i slotów w czasie',
                font: { size: 14 }
            },
            xaxis: {
                title: {text: 'Rok'},
                dtick: 1
            },
            yaxis: {
                title: {text: 'Punkty PKDaut'}
            },
            hovermode: 'closest',
            showlegend: false,
            margin: { l: 50, r: 30, t: 40, b: 50 }
        };

        var config = {
            responsive: true,
            displayModeBar: false,
            displaylogo: false,
            locale: 'pl'
        };

        Plotly.newPlot('bubble-time-chart', [bubbleTrace], layout, config);
    })();

    // === Wykres 2: Słupki po latach ===
    (function initYearBarsChart() {
        var years = Object.keys(yearAggregates).sort();

        var barTrace = {
            x: years,
            y: years.map(year => yearAggregates[year].punkty),
            type: 'bar',
            name: 'Punkty PKDaut',
            marker: {
                color: '#2196F3'
            },
            yaxis: 'y'
        };

        var lineTrace = {
            x: years,
            y: years.map(year => yearAggregates[year].sloty),
            type: 'scatter',
            mode: 'lines+markers',
            name: 'Sloty',
            line: {
                color: '#FF9800',
                width: 3
            },
            marker: {
                size: 8
            },
            yaxis: 'y2'
        };

        var layout = {
            title: {
                text: 'Suma punktów i slotów po latach',
                font: { size: 14 }
            },
            xaxis: {
                title: {text: 'Rok'},
                dtick: 1
            },
            yaxis: {
                title: {text: 'Punkty PKDaut', font: { color: '#2196F3' }},
                tickfont: { color: '#2196F3' }
            },
            yaxis2: {
                title: {text: 'Sloty', font: { color: '#FF9800' }},
                tickfont: { color: '#FF9800' },
                overlaying: 'y',
                tickmode: 'auto',
                side: 'right'
            },
            hovermode: 'x unified',
            margin: { l: 50, r: 50, t: 40, b: 50 }
        };

        var config = {
            responsive: true,
            displayModeBar: false,
            displaylogo: false,
            locale: 'pl'
        };

        Plotly.newPlot('year-bars-chart', [barTrace, lineTrace], layout, config);
    })();

    // === Wykres 3: Scatter z kolorem według roku ===
    (function initScatterTimeChart() {
        var scatterTrace = {
            x: chartData.map(d => d.slot),
            y: chartData.map(d => d.pkdaut),
            mode: 'markers',
            type: 'scatter',
            marker: {
                size: 10,
                color: chartData.map(d => d.rok),
                colorscale: [
                    [0, '#667eea'],
                    [0.25, '#4facfe'],
                    [0.5, '#43e97b'],
                    [0.75, '#ff9a56'],
                    [1, '#ff0844']
                ],
                showscale: true,
                colorbar: {
                    title: {text: 'Rok'},
                    thickness: 15,
                    len: 0.7
                },
                line: {
                    color: 'white',
                    width: 1
                }
            },
            text: chartData.map(d =>
                `<b>Rok:</b> ${d.rok}<br>` +
                `<b>PKDaut:</b> ${d.pkdaut.toFixed(2)}<br>` +
                `<b>Slot:</b> ${d.slot.toFixed(2)}<br>` +
                `<b>Status:</b> ${d.is_nazbierana ? 'Nazbierana' : 'Nie nazbierana'}`
            ),
            hovertemplate: '%{text}<extra></extra>'
        };

        var layout = {
            title: {
                text: 'Punkty vs Sloty (gradient czasu)',
                font: { size: 14 }
            },
            xaxis: {
                title: {text: 'Slot'}
            },
            yaxis: {
                title: {text: 'Punkty PKDaut'}
            },
            hovermode: 'closest',
            margin: { l: 50, r: 80, t: 40, b: 50 }
        };

        var config = {
            responsive: true,
            displayModeBar: false,
            displaylogo: false,
            locale: 'pl'
        };

        Plotly.newPlot('scatter-time-chart', [scatterTrace], layout, config);
    })();

    // === Wykres 4: Heatmap rok × ranking ===
    (function initHeatmapChart() {
        // Pogrupuj prace według roku i posortuj według PKDaut/slot
        var years = Object.keys(yearAggregates).sort();
        var heatmapData = {};

        years.forEach(year => {
            heatmapData[year] = chartData
                .filter(d => d.rok == year)
                .sort((a, b) => {
                    var ratioA = a.slot > 0 ? a.pkdaut / a.slot : 0;
                    var ratioB = b.slot > 0 ? b.pkdaut / b.slot : 0;
                    return ratioB - ratioA;
                });
        });

        // Znajdź maksymalną liczbę publikacji w dowolnym roku
        var maxPubs = Math.max(...years.map(y => heatmapData[y].length));

        // Przygotuj dane dla heatmapy
        var z = [];
        var hoverText = [];
        var yLabels = [];

        for (var i = 0; i < maxPubs; i++) {
            var row = [];
            var textRow = [];
            for (var j = 0; j < years.length; j++) {
                var year = years[j];
                var pubs = heatmapData[year];
                if (i < pubs.length) {
                    row.push(pubs[i].pkdaut);
                    textRow.push(
                        `<b>Rok:</b> ${year}<br>` +
                        `<b>Ranking:</b> #${i + 1}<br>` +
                        `<b>PKDaut:</b> ${pubs[i].pkdaut.toFixed(2)}<br>` +
                        `<b>Slot:</b> ${pubs[i].slot.toFixed(2)}`
                    );
                } else {
                    row.push(null);
                    textRow.push('');
                }
            }
            z.push(row);
            hoverText.push(textRow);
            yLabels.push(`#${i + 1}`);
        }

        var heatmapTrace = {
            z: z,
            x: years,
            y: yLabels,
            type: 'heatmap',
            colorscale: [
                [0, '#f0f0f0'],
                [0.2, '#667eea'],
                [0.4, '#4facfe'],
                [0.6, '#43e97b'],
                [0.8, '#ff9a56'],
                [1, '#ff0844']
            ],
            hovertext: hoverText,
            hovertemplate: '%{hovertext}<extra></extra>',
            colorbar: {
                title: {text: 'PKDaut'},
                thickness: 15,
                len: 0.7
            }
        };

        var layout = {
            title: {
                text: 'Ranking publikacji w latach',
                font: { size: 14 }
            },
            xaxis: {
                title: {text: 'Rok'},
                side: 'bottom'
            },
            yaxis: {
                title: {text: 'Ranking (wg PKDaut/slot)'},
                autorange: 'reversed'
            },
            margin: { l: 50, r: 80, t: 40, b: 50 }
        };

        var config = {
            responsive: true,
            displayModeBar: false,
            displaylogo: false,
            locale: 'pl'
        };

        Plotly.newPlot('heatmap-chart', [heatmapTrace], layout, config);
    })();

    // Make all charts responsive on window resize
    window.addEventListener('resize', function() {
        Plotly.Plots.resize('bubble-time-chart');
        Plotly.Plots.resize('year-bars-chart');
        Plotly.Plots.resize('scatter-time-chart');
        Plotly.Plots.resize('heatmap-chart');
    });
});
