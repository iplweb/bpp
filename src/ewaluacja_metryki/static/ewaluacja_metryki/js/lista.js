/**
 * Metryki ewaluacyjne autorów (lista.html): kółka wykorzystania slotów,
 * wykresy Plotly, filtry z automatycznym wysyłaniem, htmx (CSRF, status
 * generowania). Dawniej skrypt inline w szablonie.
 *
 * Dane z szablonu:
 * - #metryki-konfiguracja: data-widok, data-url-szczegoly (adres szczegółów
 *   z miejscami AUTOR_SLUG i DYSC_KOD),
 * - #metryki-dane (json_script): metryki z bieżącej strony listy
 *   (MetrykiListView._dane_wykresow).
 */
var KONF = document.getElementById('metryki-konfiguracja').dataset;
var DANE = JSON.parse(document.getElementById('metryki-dane').textContent);

// Gradient kółka według procentu wykorzystania slotów.
function gradientMetryki(metryka) {
    var procent = metryka.wykorzystanie;
    if (procent >= 90) {
        return ["#4CAF50", "#8BC34A"];  // Zielony gradient dla wysokich wartości
    } else if (procent >= 70) {
        return ["#FFC107", "#FF9800"];  // Żółty/pomarańczowy gradient dla średnich wartości
    } else if (procent >= 50) {
        return ["#FF9800", "#FF5722"];  // Pomarańczowy gradient
    }
    return ["#f44336", "#e91e63"];  // Czerwony gradient dla niskich wartości
}

// Polski locale; bez przycisku "Upload to Cloud" (plotly.js 4.x wysyła wykres na cloud.plotly.com)
Plotly.setPlotConfig({locale: 'pl', showSendToCloud: false});

// Inicjalizacja Foundation
$(document).foundation();

// Auto-submit form na zmianę pól
$(document).ready(function() {
    let submitTimer;

    // Inicjalizacja okrągłych pasków postępu - zdefiniuj globalnie dla HTMX
    window.initializeCircularProgressBars = function() {
        console.log('Initializing circular progress bars...');
        DANE.forEach(function(metryka) {
        // Table circles
        $('.circle-progress-' + metryka.pk).circleProgress({
            value: (metryka.wykorzystanie || 0) / 100,
            size: 70,
            thickness: 6,
            animation: { duration: 1000, easing: "circleProgressEasing" },
            fill: {
                gradient: gradientMetryki(metryka)
            }
        }).on('circle-animation-progress', function(event, progress, stepValue) {
            $(this).siblings('.progress-percentage').text(Math.round(stepValue * 100) + '%');
        });

        // Grid circles (larger, for "kola" view)
        $('.circle-progress-grid-' + metryka.pk).circleProgress({
            value: (metryka.wykorzystanie || 0) / 100,
            size: 80,
            thickness: 8,
            animation: { duration: 1000, easing: "circleProgressEasing" },
            fill: {
                gradient: gradientMetryki(metryka)
            }
        });
        });
    };

    // Wywołaj inicjalizację po załadowaniu strony
    window.initializeCircularProgressBars();

    // Dla pól tekstowych - submit po zatrzymaniu pisania
    $('.auto-submit-field[type="text"]').on('input', function() {
        clearTimeout(submitTimer);
        submitTimer = setTimeout(function() {
            $('#filter-form').submit();
        }, 500); // Czekaj 500ms po zatrzymaniu pisania
    });

    // Dla select - natychmiastowy submit
    $('select.auto-submit-field').on('change', function() {
        $('#filter-form').submit();
    });

    // Debug HTMX
    console.log('HTMX version:', htmx.version);

    // Konfiguracja HTMX dla Django CSRF - jeden globalny listener
    document.body.addEventListener('htmx:configRequest', function(evt) {
        console.log('HTMX configRequest:', evt.detail);
        // Dodaj CSRF token do wszystkich zapytań HTMX
        const csrftoken = document.querySelector('[name=csrfmiddlewaretoken]');
        if (csrftoken) {
            evt.detail.headers['X-CSRFToken'] = csrftoken.value;
        }
    });

    // Obsługa zdarzeń HTMX
    document.body.addEventListener('htmx:afterSwap', function(evt) {
        console.log('HTMX afterSwap event:', evt.detail);

        // Re-inicjalizuj Foundation dla nowych elementów (np. przyciski w status box)
        $(evt.detail.target).foundation();

        // Re-inicjalizuj okrągłe paski postępu po aktualizacji HTMX
        if (evt.detail.target.id === 'status-container' || $(evt.detail.target).find('[class^="circle-progress-"]').length > 0) {
            // Czekaj chwilę na renderowanie DOM
            setTimeout(function() {
                initializeCircularProgressBars();
            }, 100);
        }
    });

    // Obsługa odpowiedzi HTMX z triggerami (dla komunikatów z serwera)
    document.body.addEventListener('htmx:afterSettle', function(evt) {
        console.log('HTMX afterSettle event');

        // Sprawdź czy są triggery w odpowiedzi
        const xhr = evt.detail.xhr;
        if (xhr) {
            const triggerHeader = xhr.getResponseHeader('HX-Trigger');
            console.log('HX-Trigger header:', triggerHeader);

            if (triggerHeader) {
                try {
                    const triggers = JSON.parse(triggerHeader);
                    console.log('Parsed triggers:', triggers);

                    // Obsługa komunikatu sukcesu gdy generowanie zostało uruchomione
                    if (triggers.metricsStarted) {
                        const taskId = triggers.taskId || '';
                        const message = taskId
                            ? `Generowanie metryk zostało pomyślnie uruchomione (ID zadania: ${taskId}).`
                            : 'Generowanie metryk zostało pomyślnie uruchomione.';

                        if (typeof channelsBroadcast !== 'undefined') {
                            channelsBroadcast.addMessage({
                                cssClass: 'success',
                                message: message
                            });
                        } else {
                            console.log('Success:', message);
                        }

                        // Status jest już ustawiony w widoku przed zwróceniem odpowiedzi,
                        // więc HTMX automatycznie rozpocznie polling dzięki hx-trigger="every 2s"
                    }

                    // Obsługa komunikatu błędu z serwera
                    if (triggers.showError) {
                        let errorMessage = triggers.showError;
                        // Tłumaczenie angielskich komunikatów na polski
                        if (errorMessage === 'No permissions') {
                            errorMessage = 'Nie masz uprawnień do uruchomienia generowania.';
                        }

                        if (typeof channelsBroadcast !== 'undefined') {
                            channelsBroadcast.addMessage({
                                cssClass: 'alert',
                                message: errorMessage
                            });
                        } else {
                            alert('Błąd: ' + errorMessage);
                        }
                    }
                } catch (e) {
                    console.error('Error parsing triggers:', e);
                }
            }
        }
    });

    // Zdarzenia HTMX form submission
    document.body.addEventListener('htmx:beforeRequest', function(evt) {
        console.log('HTMX beforeRequest:', evt.detail);
    });

    document.body.addEventListener('htmx:afterRequest', function(evt) {
        console.log('HTMX afterRequest:', evt.detail);
    });

    // Upewnij się że formularz jest uruchamiany przez HTMX
    const genForm = document.getElementById('generowanie-form');
    if (genForm) {
        // Po wysłaniu formularza HTMX, pokaż animację ładowania w przycisku i zamknij modal
        genForm.addEventListener('htmx:beforeRequest', function(evt) {
            console.log('Form beforeRequest - closing modal immediately');
            // Na produkcji minifikacja HTML usuwa z <button> domyślne type="submit".
            const submitButton = this.querySelector('button:not([type]), [type="submit"]');
            if (submitButton) {
                submitButton.disabled = true;
                submitButton.innerHTML = '<span class="fi-loop"></span> Uruchamianie...';
            }

            // NATYCHMIASTOWE ZAMKNIĘCIE MODALU po kliknięciu przycisku
            $('#generowanie-modal').foundation('close');

            // Opcjonalnie pokaż powiadomienie o uruchomieniu
            if (typeof channelsBroadcast !== 'undefined') {
                channelsBroadcast.addMessage({
                    cssClass: 'info',
                    message: 'Uruchamianie generowania metryk...'
                });
            }
        });

        // Po otrzymaniu odpowiedzi przywróć przycisk (dla przypadku ponownego otwarcia modalu)
        genForm.addEventListener('htmx:afterRequest', function(evt) {
            console.log('Form afterRequest');
            // Na produkcji minifikacja HTML usuwa z <button> domyślne type="submit".
            const submitButton = this.querySelector('button:not([type]), [type="submit"]');
            if (submitButton) {
                // Przywróć przycisk do stanu początkowego
                submitButton.disabled = false;
                submitButton.innerHTML = '<span class="fi-play"></span> Uruchom generowanie';
            }

            // Jeśli odpowiedź zawiera sukces, pokaż powiadomienie
            if (evt.detail.successful) {
                console.log('Generation started successfully');
                if (typeof channelsBroadcast !== 'undefined') {
                    channelsBroadcast.addMessage({
                        cssClass: 'success',
                        message: 'Generowanie metryk zostało pomyślnie uruchomione!'
                    });
                }
            }
        });
    }

    // Initialize heatmap visualization
    if (KONF.widok === 'mapa_ciepla' && DANE.length) {
    (function initHeatmap() {
        // Collect data from all metryki
        var heatmapData = [];
        var textData = [];

        DANE.forEach(function(metryka) {
        heatmapData.push({
            x: metryka.slot_nazbierany,
            y: metryka.punkty_nazbierane,
            autor: metryka.autor,
            autor_slug: metryka.autor_slug,
            dyscyplina_kod: metryka.dyscyplina_kod,
            jednostka: metryka.jednostka,
            pkdaut_slot: metryka.pkdaut_slot,
            wykorzystanie: metryka.wykorzystanie,
            slot_max: metryka.slot_max
        });
        });

        // Prepare data for Plotly scatter plot with hover info
        var trace = {
            x: heatmapData.map(d => d.x),
            y: heatmapData.map(d => d.y),
            mode: 'markers',
            type: 'scatter',
            marker: {
                size: 8,
                color: heatmapData.map(d => d.pkdaut_slot),
                colorscale: [
                    [0.0, '#667eea'],    // Cold purple
                    [0.2, '#4facfe'],    // Cold blue
                    [0.4, '#43e97b'],    // Cool cyan
                    [0.6, '#ffecd2'],    // Moderate warm
                    [0.8, '#ff9a56'],    // Warm orange
                    [1.0, '#ff0844']     // Hot red
                ],
                showscale: true,
                colorbar: {
                    title: {text: 'PKDaut/slot', side: 'right'},
                    thickness: 20,
                    len: 0.7
                },
                line: {
                    color: 'rgba(255, 255, 255, 0.5)',
                    width: 1
                }
            },
            text: heatmapData.map(d =>
                `<b>${d.autor}</b><br>` +
                `Jednostka: ${d.jednostka}<br>` +
                `Sloty: ${d.x.toFixed(2)} / ${d.slot_max.toFixed(2)}<br>` +
                `Punkty: ${d.y.toFixed(2)}<br>` +
                `PKDaut/slot: ${d.pkdaut_slot.toFixed(2)}<br>` +
                `Wykorzystanie: ${d.wykorzystanie.toFixed(1)}%`
            ),
            hovertemplate: '%{text}<extra></extra>'
        };

        var layout = {
            title: {
                text: 'Rozkład autorów: sloty vs punkty (N=' + heatmapData.length + ')',
                font: {
                    size: 18
                }
            },
            xaxis: {
                title: {text: 'Slot nazbierany'},
                range: [0, 4.2],
                dtick: 0.5,
                gridcolor: '#e0e0e0'
            },
            yaxis: {
                title: {text: 'Punkty nazbierane (PKDaut)'},
                range: [0, 820],
                dtick: 100,
                gridcolor: '#e0e0e0'
            },
            hovermode: 'closest',
            plot_bgcolor: '#fafafa',
            paper_bgcolor: '#ffffff',
            margin: {
                l: 60,
                r: 100,
                t: 60,
                b: 60
            }
        };

        var config = {
            responsive: true,
            displayModeBar: true,
            modeBarButtonsToRemove: ['lasso2d', 'select2d'],
            displaylogo: false,
            locale: 'pl'
        };

        Plotly.newPlot('heatmap-container', [trace], layout, config);

        // Add click handler to navigate to author details
        document.getElementById('heatmap-container').on('plotly_click', function(data) {
            if (data.points && data.points.length > 0) {
                const pointIndex = data.points[0].pointIndex;
                const clickedData = heatmapData[pointIndex];
                if (clickedData && clickedData.autor_slug && clickedData.dyscyplina_kod) {
                    const url = KONF.urlSzczegoly
                        .replace('AUTOR_SLUG', clickedData.autor_slug)
                        .replace('DYSC_KOD', clickedData.dyscyplina_kod);
                    window.location.href = url;
                }
            }
        });

        // Make responsive on window resize
        window.addEventListener('resize', function() {
            Plotly.Plots.resize('heatmap-container');
        });
    })();
    }

    // Initialize blocky heatmap visualization (2D histogram)
    if (KONF.widok === 'mapa_ciepla_bloki' && DANE.length) {
    (function initBlockyHeatmap() {
        // Collect data from all metryki
        var xData = [];
        var yData = [];

        DANE.forEach(function(metryka) {
        xData.push(metryka.slot_nazbierany);
        yData.push(metryka.punkty_nazbierane);
        });

        // Create 2D histogram (blocky heatmap)
        var trace = {
            x: xData,
            y: yData,
            type: 'histogram2d',
            colorscale: [
                [0.0, '#f0f0f0'],    // Very light gray for empty/low density
                [0.1, '#667eea'],    // Cold purple
                [0.25, '#4facfe'],   // Cold blue
                [0.4, '#43e97b'],    // Cool cyan
                [0.55, '#ffecd2'],   // Moderate warm
                [0.7, '#ff9a56'],    // Warm orange
                [0.85, '#ff6a88'],   // Hot pink
                [1.0, '#ff0844']     // Hot red
            ],
            colorbar: {
                title: {text: 'Liczba<br>autorów', side: 'right'},
                thickness: 20,
                len: 0.7
            },
            xbins: {
                start: 0,
                end: 4,
                size: 0.2  // Width of each bin in x-axis (smaller = more granular)
            },
            ybins: {
                start: 0,
                end: 800,
                size: 40   // Height of each bin in y-axis
            },
            hovertemplate: 'Sloty: %{x}<br>Punkty: %{y}<br>Liczba autorów: %{z}<extra></extra>'
        };

        var layout = {
            title: {
                text: 'Mapa ciepła (histogram 2D): rozkład gęstości autorów (N=' + xData.length + ')',
                font: {
                    size: 18
                }
            },
            xaxis: {
                title: {text: 'Slot nazbierany'},
                range: [0, 4.2],
                dtick: 0.5,
                gridcolor: '#e0e0e0'
            },
            yaxis: {
                title: {text: 'Punkty nazbierane (PKDaut)'},
                range: [0, 820],
                dtick: 100,
                gridcolor: '#e0e0e0'
            },
            plot_bgcolor: '#fafafa',
            paper_bgcolor: '#ffffff',
            margin: {
                l: 60,
                r: 100,
                t: 60,
                b: 60
            }
        };

        var config = {
            responsive: true,
            displayModeBar: true,
            modeBarButtonsToRemove: ['lasso2d', 'select2d'],
            displaylogo: false,
            locale: 'pl'
        };

        Plotly.newPlot('heatmap-blocky-container', [trace], layout, config);

        // Make responsive on window resize
        window.addEventListener('resize', function() {
            Plotly.Plots.resize('heatmap-blocky-container');
        });
    })();
    }

    // Initialize contour plot visualization
    if (KONF.widok === 'mapa_konturowa' && DANE.length) {
    (function initContourPlot() {
        // Collect data from all metryki
        var xData = [];
        var yData = [];

        DANE.forEach(function(metryka) {
        xData.push(metryka.slot_nazbierany);
        yData.push(metryka.punkty_nazbierane);
        });

        // Create contour plot using histogram2dcontour
        var trace = {
            x: xData,
            y: yData,
            type: 'histogram2dcontour',
            colorscale: [
                [0.0, '#667eea'],    // Cold purple
                [0.2, '#4facfe'],    // Cold blue
                [0.4, '#43e97b'],    // Cool cyan
                [0.6, '#ffecd2'],    // Moderate warm
                [0.8, '#ff9a56'],    // Warm orange
                [1.0, '#ff0844']     // Hot red
            ],
            colorbar: {
                title: {text: 'Gęstość', side: 'right'},
                thickness: 20,
                len: 0.7
            },
            contours: {
                coloring: 'heatmap',
                showlabels: true,
                labelfont: {
                    size: 10,
                    color: 'white'
                }
            },
            xbins: {
                start: 0,
                end: 4,
                size: 0.2
            },
            ybins: {
                start: 0,
                end: 800,
                size: 40
            },
            hovertemplate: 'Sloty: %{x}<br>Punkty: %{y}<br>Gęstość: %{z}<extra></extra>'
        };

        var layout = {
            title: {
                text: 'Mapa konturowa: rozkład gęstości autorów (N=' + xData.length + ')',
                font: {
                    size: 18
                }
            },
            xaxis: {
                title: {text: 'Slot nazbierany'},
                range: [0, 4.2],
                dtick: 0.5,
                gridcolor: '#e0e0e0'
            },
            yaxis: {
                title: {text: 'Punkty nazbierane (PKDaut)'},
                range: [0, 820],
                dtick: 100,
                gridcolor: '#e0e0e0'
            },
            plot_bgcolor: '#fafafa',
            paper_bgcolor: '#ffffff',
            margin: {
                l: 60,
                r: 100,
                t: 60,
                b: 60
            }
        };

        var config = {
            responsive: true,
            displayModeBar: true,
            modeBarButtonsToRemove: ['lasso2d', 'select2d'],
            displaylogo: false,
            locale: 'pl'
        };

        Plotly.newPlot('contour-container', [trace], layout, config);

        // Make responsive on window resize
        window.addEventListener('resize', function() {
            Plotly.Plots.resize('contour-container');
        });
    })();
    }

    // Initialize bubble chart visualization
    if (KONF.widok === 'wykres_babelkowy' && DANE.length) {
    (function initBubbleChart() {
        // Collect data from all metryki
        var bubbleData = [];

        DANE.forEach(function(metryka) {
        bubbleData.push({
            x: metryka.slot_nazbierany,
            y: metryka.punkty_nazbierane,
            autor: metryka.autor,
            autor_slug: metryka.autor_slug,
            dyscyplina_kod: metryka.dyscyplina_kod,
            jednostka: metryka.jednostka,
            pkdaut_slot: metryka.pkdaut_slot,
            wykorzystanie: metryka.wykorzystanie,
            slot_max: metryka.slot_max,
            liczba_prac: metryka.liczba_prac
        });
        });

        // Create bubble chart (scatter with variable size)
        var trace = {
            x: bubbleData.map(d => d.x),
            y: bubbleData.map(d => d.y),
            mode: 'markers',
            type: 'scatter',
            marker: {
                size: bubbleData.map(d => Math.max(10, Math.min(50, d.liczba_prac * 3))),  // Size based on number of works
                color: bubbleData.map(d => d.pkdaut_slot),
                colorscale: [
                    [0.0, '#667eea'],    // Cold purple
                    [0.2, '#4facfe'],    // Cold blue
                    [0.4, '#43e97b'],    // Cool cyan
                    [0.6, '#ffecd2'],    // Moderate warm
                    [0.8, '#ff9a56'],    // Warm orange
                    [1.0, '#ff0844']     // Hot red
                ],
                showscale: true,
                colorbar: {
                    title: {text: 'PKDaut/slot', side: 'right'},
                    thickness: 20,
                    len: 0.7
                },
                line: {
                    color: 'rgba(255, 255, 255, 0.6)',
                    width: 2
                },
                opacity: 0.7
            },
            text: bubbleData.map(d =>
                `<b>${d.autor}</b><br>` +
                `Jednostka: ${d.jednostka}<br>` +
                `Sloty: ${d.x.toFixed(2)} / ${d.slot_max.toFixed(2)}<br>` +
                `Punkty: ${d.y.toFixed(2)}<br>` +
                `PKDaut/slot: ${d.pkdaut_slot.toFixed(2)}<br>` +
                `Liczba prac: ${d.liczba_prac}<br>` +
                `Wykorzystanie: ${d.wykorzystanie.toFixed(1)}%`
            ),
            hovertemplate: '%{text}<extra></extra>'
        };

        var layout = {
            title: {
                text: 'Wykres bąbelkowy: wielkość = liczba prac, kolor = PKDaut/slot (N=' + bubbleData.length + ')',
                font: {
                    size: 18
                }
            },
            xaxis: {
                title: {text: 'Slot nazbierany'},
                range: [0, 4.2],
                dtick: 0.5,
                gridcolor: '#e0e0e0'
            },
            yaxis: {
                title: {text: 'Punkty nazbierane (PKDaut)'},
                range: [0, 820],
                dtick: 100,
                gridcolor: '#e0e0e0'
            },
            hovermode: 'closest',
            plot_bgcolor: '#fafafa',
            paper_bgcolor: '#ffffff',
            margin: {
                l: 60,
                r: 100,
                t: 60,
                b: 60
            }
        };

        var config = {
            responsive: true,
            displayModeBar: true,
            modeBarButtonsToRemove: ['lasso2d', 'select2d'],
            displaylogo: false,
            locale: 'pl'
        };

        Plotly.newPlot('bubble-container', [trace], layout, config);

        // Add click handler to navigate to author details
        document.getElementById('bubble-container').on('plotly_click', function(data) {
            if (data.points && data.points.length > 0) {
                const pointIndex = data.points[0].pointIndex;
                const clickedData = bubbleData[pointIndex];
                if (clickedData && clickedData.autor_slug && clickedData.dyscyplina_kod) {
                    const url = KONF.urlSzczegoly
                        .replace('AUTOR_SLUG', clickedData.autor_slug)
                        .replace('DYSC_KOD', clickedData.dyscyplina_kod);
                    window.location.href = url;
                }
            }
        });

        // Make responsive on window resize
        window.addEventListener('resize', function() {
            Plotly.Plots.resize('bubble-container');
        });
    })();
    }

    // Initialize contour + scatter overlay visualization
    if (KONF.widok === 'kontury_z_punktami' && DANE.length) {
    (function initContourScatter() {
        // Collect data from all metryki
        var xData = [];
        var yData = [];
        var scatterData = [];

        DANE.forEach(function(metryka) {
        xData.push(metryka.slot_nazbierany);
        yData.push(metryka.punkty_nazbierane);
        scatterData.push({
            x: metryka.slot_nazbierany,
            y: metryka.punkty_nazbierane,
            autor: metryka.autor,
            autor_slug: metryka.autor_slug,
            dyscyplina_kod: metryka.dyscyplina_kod,
            jednostka: metryka.jednostka,
            pkdaut_slot: metryka.pkdaut_slot,
            wykorzystanie: metryka.wykorzystanie,
            slot_max: metryka.slot_max
        });
        });

        // Contour layer
        var contourTrace = {
            x: xData,
            y: yData,
            type: 'histogram2dcontour',
            colorscale: [
                [0.0, 'rgba(102, 126, 234, 0.3)'],    // Cold purple (transparent)
                [0.2, 'rgba(79, 172, 254, 0.4)'],     // Cold blue
                [0.4, 'rgba(67, 233, 123, 0.5)'],     // Cool cyan
                [0.6, 'rgba(255, 236, 210, 0.6)'],    // Moderate warm
                [0.8, 'rgba(255, 154, 86, 0.7)'],     // Warm orange
                [1.0, 'rgba(255, 8, 68, 0.8)']        // Hot red
            ],
            showscale: false,
            contours: {
                coloring: 'heatmap',
                showlines: true,
                linewidth: 1
            },
            xbins: {
                start: 0,
                end: 4,
                size: 0.2
            },
            ybins: {
                start: 0,
                end: 800,
                size: 40
            },
            name: 'Gęstość',
            hoverinfo: 'skip'
        };

        // Scatter layer on top
        var scatterTrace = {
            x: scatterData.map(d => d.x),
            y: scatterData.map(d => d.y),
            mode: 'markers',
            type: 'scatter',
            marker: {
                size: 6,
                color: scatterData.map(d => d.pkdaut_slot),
                colorscale: [
                    [0.0, '#667eea'],    // Cold purple
                    [0.2, '#4facfe'],    // Cold blue
                    [0.4, '#43e97b'],    // Cool cyan
                    [0.6, '#ffecd2'],    // Moderate warm
                    [0.8, '#ff9a56'],    // Warm orange
                    [1.0, '#ff0844']     // Hot red
                ],
                showscale: true,
                colorbar: {
                    title: {text: 'PKDaut/slot', side: 'right'},
                    thickness: 20,
                    len: 0.7
                },
                line: {
                    color: 'rgba(0, 0, 0, 0.3)',
                    width: 1
                }
            },
            text: scatterData.map(d =>
                `<b>${d.autor}</b><br>` +
                `Jednostka: ${d.jednostka}<br>` +
                `Sloty: ${d.x.toFixed(2)} / ${d.slot_max.toFixed(2)}<br>` +
                `Punkty: ${d.y.toFixed(2)}<br>` +
                `PKDaut/slot: ${d.pkdaut_slot.toFixed(2)}<br>` +
                `Wykorzystanie: ${d.wykorzystanie.toFixed(1)}%`
            ),
            hovertemplate: '%{text}<extra></extra>',
            name: 'Autorzy'
        };

        var layout = {
            title: {
                text: 'Kontury z punktami: gęstość + indywidualni autorzy (N=' + xData.length + ')',
                font: {
                    size: 18
                }
            },
            xaxis: {
                title: {text: 'Slot nazbierany'},
                range: [0, 4.2],
                dtick: 0.5,
                gridcolor: '#e0e0e0'
            },
            yaxis: {
                title: {text: 'Punkty nazbierane (PKDaut)'},
                range: [0, 820],
                dtick: 100,
                gridcolor: '#e0e0e0'
            },
            hovermode: 'closest',
            plot_bgcolor: '#fafafa',
            paper_bgcolor: '#ffffff',
            margin: {
                l: 60,
                r: 100,
                t: 60,
                b: 60
            }
        };

        var config = {
            responsive: true,
            displayModeBar: true,
            modeBarButtonsToRemove: ['lasso2d', 'select2d'],
            displaylogo: false,
            locale: 'pl'
        };

        Plotly.newPlot('contour-scatter-container', [contourTrace, scatterTrace], layout, config);

        // Add click handler to navigate to author details (only for scatter points, not contour)
        document.getElementById('contour-scatter-container').on('plotly_click', function(data) {
            if (data.points && data.points.length > 0) {
                // Only handle clicks on scatter layer (curveNumber 1), not contour layer (curveNumber 0)
                if (data.points[0].curveNumber === 1) {
                    const pointIndex = data.points[0].pointIndex;
                    const clickedData = scatterData[pointIndex];
                    if (clickedData && clickedData.autor_slug && clickedData.dyscyplina_kod) {
                        const url = KONF.urlSzczegoly
                            .replace('AUTOR_SLUG', clickedData.autor_slug)
                            .replace('DYSC_KOD', clickedData.dyscyplina_kod);
                        window.location.href = url;
                    }
                }
            }
        });

        // Make responsive on window resize
        window.addEventListener('resize', function() {
            Plotly.Plots.resize('contour-scatter-container');
        });
    })();
    }

    // Initialize efektywność bąbelki visualization
    if (KONF.widok === 'efektywnosc_babelki' && DANE.length) {
    (function initEfektywnoscBabelki() {
        // Collect data from all metryki
        var efektywnoscData = [];

        DANE.forEach(function(metryka) {
        efektywnoscData.push({
            x: metryka.wykorzystanie,
            y: metryka.pkdaut_slot,
            autor: metryka.autor,
            autor_slug: metryka.autor_slug,
            dyscyplina_kod: metryka.dyscyplina_kod,
            jednostka: metryka.jednostka,
            pkdaut_slot: metryka.pkdaut_slot,
            wykorzystanie: metryka.wykorzystanie,
            slot_max: metryka.slot_max,
            liczba_prac: metryka.liczba_prac
        });
        });

        // Create bubble chart for effectiveness
        var trace = {
            x: efektywnoscData.map(d => d.x),
            y: efektywnoscData.map(d => d.y),
            mode: 'markers',
            type: 'scatter',
            marker: {
                size: efektywnoscData.map(d => Math.max(8, Math.min(40, d.liczba_prac * 2))),  // Size based on number of works
                color: efektywnoscData.map(d => d.pkdaut_slot),
                colorscale: [
                    [0.0, '#667eea'],    // Cold purple
                    [0.2, '#4facfe'],    // Cold blue
                    [0.4, '#43e97b'],    // Cool cyan
                    [0.6, '#ffecd2'],    // Moderate warm
                    [0.8, '#ff9a56'],    // Warm orange
                    [1.0, '#ff0844']     // Hot red
                ],
                showscale: true,
                colorbar: {
                    title: {text: 'PKDaut/slot', side: 'right'},
                    thickness: 20,
                    len: 0.7
                },
                line: {
                    color: 'rgba(255, 255, 255, 0.6)',
                    width: 2
                },
                opacity: 0.7
            },
            text: efektywnoscData.map(d =>
                `<b>${d.autor}</b><br>` +
                `Jednostka: ${d.jednostka}<br>` +
                `Wykorzystanie slotów: ${d.wykorzystanie.toFixed(1)}%<br>` +
                `PKDaut/slot: ${d.pkdaut_slot.toFixed(2)}<br>` +
                `Liczba prac: ${d.liczba_prac}<br>` +
                `Sloty: ${d.x.toFixed(1)}% / 100%`
            ),
            hovertemplate: '%{text}<extra></extra>'
        };

        var layout = {
            title: {
                text: 'Efektywność bąbelki: wykorzystanie slotów vs PKDaut/slot (N=' + efektywnoscData.length + ')',
                font: {
                    size: 18
                }
            },
            xaxis: {
                title: {text: 'Procent wypełnienia slotów (%)'},
                range: [0, 105],
                dtick: 10,
                gridcolor: '#e0e0e0'
            },
            yaxis: {
                title: {text: 'Średnia PKDaut/slot'},
                range: [0, 250],
                dtick: 25,
                gridcolor: '#e0e0e0'
            },
            hovermode: 'closest',
            plot_bgcolor: '#fafafa',
            paper_bgcolor: '#ffffff',
            margin: {
                l: 60,
                r: 100,
                t: 60,
                b: 60
            }
        };

        var config = {
            responsive: true,
            displayModeBar: true,
            modeBarButtonsToRemove: ['lasso2d', 'select2d'],
            displaylogo: false,
            locale: 'pl'
        };

        Plotly.newPlot('efektywnosc-babelki-container', [trace], layout, config);

        // Add click handler to navigate to author details
        document.getElementById('efektywnosc-babelki-container').on('plotly_click', function(data) {
            if (data.points && data.points.length > 0) {
                const pointIndex = data.points[0].pointIndex;
                const clickedData = efektywnoscData[pointIndex];
                if (clickedData && clickedData.autor_slug && clickedData.dyscyplina_kod) {
                    const url = KONF.urlSzczegoly
                        .replace('AUTOR_SLUG', clickedData.autor_slug)
                        .replace('DYSC_KOD', clickedData.dyscyplina_kod);
                    window.location.href = url;
                }
            }
        });

        // Make responsive on window resize
        window.addEventListener('resize', function() {
            Plotly.Plots.resize('efektywnosc-babelki-container');
        });
    })();
    }

    // Funkcja nawigacji do szczegółów
    function navigateToDetails($row) {
        var autorSlug = $row.data('autor-slug');
        var dyscyplinaKod = $row.data('dyscyplina-kod');

        if (autorSlug && dyscyplinaKod) {
            var url = KONF.urlSzczegoly
                .replace('AUTOR_SLUG', autorSlug)
                .replace('DYSC_KOD', dyscyplinaKod);
            window.location.href = url;
        }
    }

    // Obsługa kliknięcia na wiersz tabeli
    $('.clickable-row').on('click', function(e) {
        // Nie przekierowuj jeśli kliknięto na link, przycisk lub element w kolumnie akcji
        if ($(e.target).closest('a, button, .button').length > 0) {
            return;
        }
        navigateToDetails($(this));
    });

    // Obsługa klawiatury (Enter i Spacja)
    $('.clickable-row').on('keydown', function(e) {
        if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            navigateToDetails($(this));
        }
    });

    // Efekt hover klikalnych wierszy: _ewaluacja-metryki-kolory.scss (styl
    // inline z JS był jasny także w trybie ciemnym).

    // Initialize efektywność mapa ciepła visualization
    if (KONF.widok === 'efektywnosc_mapa_ciepla' && DANE.length) {
    (function initEfektywnoscMapaCiepla() {
        // Collect data from all metryki
        var xData = [];
        var yData = [];

        DANE.forEach(function(metryka) {
        xData.push(metryka.wykorzystanie);
        yData.push(metryka.pkdaut_slot);
        });

        // Create 2D histogram for effectiveness heatmap
        var trace = {
            x: xData,
            y: yData,
            type: 'histogram2d',
            colorscale: [
                [0.0, '#f0f0f0'],    // Very light gray for empty/low density
                [0.1, '#667eea'],    // Cold purple
                [0.25, '#4facfe'],   // Cold blue
                [0.4, '#43e97b'],    // Cool cyan
                [0.55, '#ffecd2'],   // Moderate warm
                [0.7, '#ff9a56'],    // Warm orange
                [0.85, '#ff6a88'],   // Hot pink
                [1.0, '#ff0844']     // Hot red
            ],
            colorbar: {
                title: {text: 'Liczba<br>autorów', side: 'right'},
                thickness: 20,
                len: 0.7
            },
            xbins: {
                start: 0,
                end: 100,
                size: 5   // Width of each bin in x-axis (5% bins)
            },
            ybins: {
                start: 0,
                end: 250,
                size: 10   // Height of each bin in y-axis
            },
            hovertemplate: 'Wykorzystanie: %{x}%<br>PKDaut/slot: %{y}<br>Liczba autorów: %{z}<extra></extra>'
        };

        var layout = {
            title: {
                text: 'Efektywność mapa ciepła: gęstość rozkładu efektywności (N=' + xData.length + ')',
                font: {
                    size: 18
                }
            },
            xaxis: {
                title: {text: 'Procent wypełnienia slotów (%)'},
                range: [0, 105],
                dtick: 10,
                gridcolor: '#e0e0e0'
            },
            yaxis: {
                title: {text: 'Średnia PKDaut/slot'},
                range: [0, 250],
                dtick: 25,
                gridcolor: '#e0e0e0'
            },
            plot_bgcolor: '#fafafa',
            paper_bgcolor: '#ffffff',
            margin: {
                l: 60,
                r: 100,
                t: 60,
                b: 60
            }
        };

        var config = {
            responsive: true,
            displayModeBar: true,
            modeBarButtonsToRemove: ['lasso2d', 'select2d'],
            displaylogo: false,
            locale: 'pl'
        };

        Plotly.newPlot('efektywnosc-mapa-ciepla-container', [trace], layout, config);

        // Make responsive on window resize
        window.addEventListener('resize', function() {
            Plotly.Plots.resize('efektywnosc-mapa-ciepla-container');
        });
    })();
    }
});
