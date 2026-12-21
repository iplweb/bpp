/**
 * Optymalizacja publikacji: okno ze statusem generowania metryk
 * (pokazStatusGenerowania, wołane przez data-action="pokaz-status-generowania"
 * z bpp/js/event-handlers.js). Adresy z data-url-status i data-url-listy
 * elementu #status-modal. Dawniej skrypt inline.
 */
function pokazStatusGenerowania() {
    const modal = new Foundation.Reveal($('#status-modal'));

    // Pokaż modal z komunikatem ładowania
    $('#status-content').html('<p class="ewaluacja-optymalizuj__modal-loading"><span class="fi-refresh ewaluacja-optymalizuj__modal-loading-icon"></span><br>Ładowanie...</p>');
    modal.open();

    // Pobierz JSON ze statusem
    fetch(document.getElementById('status-modal').dataset.urlStatus)
        .then(response => response.json())
        .then(data => {
            // Wartości z odpowiedzi (np. treść komunikatu) wstawiamy do
            // HTML-a wyłącznie po zamianie znaków specjalnych na encje.
            const naEncje = (tekst) => String(tekst)
                .replace(/&/g, '&amp;')
                .replace(/</g, '&lt;')
                .replace(/>/g, '&gt;')
                .replace(/"/g, '&quot;')
                .replace(/'/g, '&#39;');

            // Formatuj datę
            const formatujDate = (isoString) => {
                if (!isoString) return 'Brak danych';
                const date = new Date(isoString);
                return date.toLocaleString('pl-PL', {
                    year: 'numeric',
                    month: '2-digit',
                    day: '2-digit',
                    hour: '2-digit',
                    minute: '2-digit',
                    second: '2-digit'
                });
            };

            // Określ status
            let statusHtml = '';
            if (data.w_trakcie) {
                statusHtml = '<span class="ewaluacja-optymalizuj__status-indicator ewaluacja-optymalizuj__status-indicator--in-progress"><span class="fi-clock"></span> W trakcie</span>';
            } else if (data.data_zakonczenia) {
                statusHtml = '<span class="ewaluacja-optymalizuj__status-indicator ewaluacja-optymalizuj__status-indicator--completed"><span class="fi-check"></span> Zakończone</span>';
            } else {
                statusHtml = '<span class="ewaluacja-optymalizuj__status-indicator ewaluacja-optymalizuj__status-indicator--no-data"><span class="fi-info"></span> Brak danych</span>';
            }

            // Buduj HTML
            let html = '<table class="ewaluacja-optymalizuj__status-table">';
            html += '<tbody>';

            // Status
            html += '<tr class="ewaluacja-optymalizuj__status-row">';
            html += '<td class="ewaluacja-optymalizuj__status-cell ewaluacja-optymalizuj__status-cell--label">Status</td>';
            html += '<td class="ewaluacja-optymalizuj__status-cell">' + statusHtml + '</td>';
            html += '</tr>';

            // Data rozpoczęcia
            if (data.data_rozpoczecia) {
                html += '<tr class="ewaluacja-optymalizuj__status-row">';
                html += '<td class="ewaluacja-optymalizuj__status-cell ewaluacja-optymalizuj__status-cell--label">Data rozpoczęcia</td>';
                html += '<td class="ewaluacja-optymalizuj__status-cell">' + formatujDate(data.data_rozpoczecia) + '</td>';
                html += '</tr>';
            }

            // Data zakończenia
            if (data.data_zakonczenia) {
                html += '<tr class="ewaluacja-optymalizuj__status-row">';
                html += '<td class="ewaluacja-optymalizuj__status-cell ewaluacja-optymalizuj__status-cell--label">Data zakończenia</td>';
                html += '<td class="ewaluacja-optymalizuj__status-cell">' + formatujDate(data.data_zakonczenia) + '</td>';
                html += '</tr>';
            }

            // Liczba do przetworzenia
            html += '<tr class="ewaluacja-optymalizuj__status-row">';
            html += '<td class="ewaluacja-optymalizuj__status-cell ewaluacja-optymalizuj__status-cell--label">Liczba do przetworzenia</td>';
            html += '<td class="ewaluacja-optymalizuj__status-cell">' + naEncje(data.liczba_do_przetworzenia) + '</td>';
            html += '</tr>';

            // Liczba przetworzonych
            html += '<tr class="ewaluacja-optymalizuj__status-row">';
            html += '<td class="ewaluacja-optymalizuj__status-cell ewaluacja-optymalizuj__status-cell--label">Liczba przetworzonych</td>';
            html += '<td class="ewaluacja-optymalizuj__status-cell"><strong class="ewaluacja-optymalizuj__status-value--blue">' + naEncje(data.liczba_przetworzonych) + '</strong></td>';
            html += '</tr>';

            // Postęp (jeśli w trakcie)
            if (data.w_trakcie && data.procent) {
                html += '<tr class="ewaluacja-optymalizuj__status-row">';
                html += '<td class="ewaluacja-optymalizuj__status-cell ewaluacja-optymalizuj__status-cell--label">Postęp</td>';
                html += '<td class="ewaluacja-optymalizuj__status-cell"><strong class="ewaluacja-optymalizuj__status-value--orange">' + naEncje(data.procent) + '%</strong></td>';
                html += '</tr>';
            }

            // Liczba błędów
            html += '<tr class="ewaluacja-optymalizuj__status-row">';
            html += '<td class="ewaluacja-optymalizuj__status-cell ewaluacja-optymalizuj__status-cell--label">Liczba błędów</td>';
            let bledyClass = data.liczba_bledow > 0 ? 'ewaluacja-optymalizuj__status-value--red' : 'ewaluacja-optymalizuj__status-value--green';
            html += '<td class="ewaluacja-optymalizuj__status-cell"><strong class="' + bledyClass + '">' + naEncje(data.liczba_bledow) + '</strong></td>';
            html += '</tr>';

            // Ostatni komunikat
            if (data.ostatni_komunikat) {
                html += '<tr class="ewaluacja-optymalizuj__status-row">';
                html += '<td class="ewaluacja-optymalizuj__status-cell ewaluacja-optymalizuj__status-cell--label">Ostatni komunikat</td>';
                html += '<td class="ewaluacja-optymalizuj__status-cell"><code class="ewaluacja-optymalizuj__status-code">' + naEncje(data.ostatni_komunikat) + '</code></td>';
                html += '</tr>';
            }

            html += '</tbody>';
            html += '</table>';

            // Dodaj przycisk do listy metryk
            html += '<div class="ewaluacja-optymalizuj__status-footer">';
            const urlListy = naEncje(document.getElementById('status-modal').dataset.urlListy);
            html += '<a href="' + urlListy + '" class="button"><span class="fi-list"></span> Przejdź do listy metryk</a>';
            html += '</div>';

            // xss-ok: dane z odpowiedzi przeszły przez naEncje()
            $('#status-content').html(html);
        })
        .catch(error => {
            console.error('Błąd pobierania statusu:', error);
            $('#status-content').html('<div class="alert-box alert">Błąd podczas pobierania statusu generowania.</div>');
        });
}
