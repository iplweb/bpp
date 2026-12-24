/**
 * Deduplikator autorów — strona porównania kandydatów (scalanie, oznaczanie
 * nie-duplikatów, usuwanie, podpowiedzi nazwisk, scalanie hurtowe).
 *
 * Dawniej skrypt inline w duplicate_authors.html. Adresy, token CSRF i próg
 * pewności: atrybuty data-* elementu #deduplikator-konfiguracja; teksty:
 * json_script #deduplikator-teksty. Skrypt klasyczny (nie moduł) — funkcje
 * i zmienne zostają globalne jak w dawnej wersji.
 */
var KONF = document.getElementById('deduplikator-konfiguracja').dataset;

// Teksty w bieżącym języku (json_script na górze strony); t() podstawia
// placeholdery %(nazwa)s i zamienia %% na %.
var TEKSTY = JSON.parse(document.getElementById('deduplikator-teksty').textContent) || {};
function t(klucz, wartosci) {
    var tekst = TEKSTY[klucz] || klucz;
    Object.keys(wartosci || {}).forEach(function(nazwa) {
        tekst = tekst.split('%(' + nazwa + ')s').join(String(wartosci[nazwa]));
    });
    return tekst.split('%%').join('%');
}

// Move messages from base placeholder to local placeholder to respect sidebar layout
function relocateMessages() {
    const baseMessages = document.getElementById('messagesPlaceholder');
    const localMessages = document.getElementById('localMessagesPlaceholder');

    if (baseMessages && localMessages) {
        // Move all children from base to local placeholder
        while (baseMessages.firstChild) {
            localMessages.appendChild(baseMessages.firstChild);
        }

        // Also listen for any new messages that might be added dynamically
        const observer = new MutationObserver(function(mutations) {
            mutations.forEach(function(mutation) {
                if (mutation.addedNodes.length > 0) {
                    // Move new messages to local placeholder
                    while (baseMessages.firstChild) {
                        localMessages.appendChild(baseMessages.firstChild);
                    }
                }
            });
        });

        // Observe the base placeholder for new messages
        observer.observe(baseMessages, { childList: true });
    }
}

// Adjust sidebar position and height
function adjustSidebarPosition() {
    const sidebar = document.querySelector('.left-menu-sidebar');
    const breadcrumbs = document.getElementById('breadcrumbs-wrapper');
    const footer = document.querySelector('.grid-container-fluid[style*="z-index: 10"]') ||
                  document.querySelector('.grid-container-fluid[style*="background-color: #f8f8f8"]');

    if (sidebar && breadcrumbs) {
        // Get breadcrumbs exact bottom position (including its border)
        const breadcrumbsRect = breadcrumbs.getBoundingClientRect();
        const breadcrumbsStyles = window.getComputedStyle(breadcrumbs);
        const breadcrumbsBorder = parseFloat(breadcrumbsStyles.borderBottomWidth) || 0;
        const topPosition = breadcrumbsRect.bottom; // This already includes the border

        // Set sidebar top position to align exactly with breadcrumbs bottom
        sidebar.style.top = topPosition + 'px';

        // Calculate height to stop before footer
        let sidebarHeight;
        if (footer) {
            const footerRect = footer.getBoundingClientRect();

            // If footer is visible in viewport, adjust height to stop at footer
            if (footerRect.top < window.innerHeight) {
                // Calculate exact height to stop just before footer
                sidebarHeight = footerRect.top - topPosition - 10; // 10px gap before footer

                // If the calculated height is too small, set minimum height
                if (sidebarHeight < 300) {
                    sidebarHeight = 300;
                }
            } else {
                // Footer not in viewport, use full viewport height
                sidebarHeight = window.innerHeight - topPosition;
            }
        } else {
            // No footer found, use full viewport height
            sidebarHeight = window.innerHeight - topPosition ;
        }

        // Apply the calculated height
        sidebar.style.height = sidebarHeight + 'px';

        // Keep z-index at 0 so sidebar remains visible but behind other elements
        sidebar.style.zIndex = '0';
    }
}

// Adjust on page load
document.addEventListener('DOMContentLoaded', function() {
    adjustSidebarPosition();
    relocateMessages(); // Move messages to respect sidebar layout
    scrollToHashTarget(); // Po kliknięciu filtra pewności scroll-do-mozliwe-duplikaty
});

// Po nawigacji z fragmentem URL (np. ?confidence=high#mozliwe-duplikaty)
// przeglądarka domyślnie skoczy do elementu, ale sticky header BPP go
// schowa. Używamy oficjalnego helpera bpp.scrollToVisible, jak wymagane
// w CLAUDE.md.
function scrollToHashTarget() {
    var hash = window.location.hash;
    if (!hash || hash.length < 2) return;
    var el = document.getElementById(hash.substring(1));
    if (!el) return;
    if (window.bpp && typeof window.bpp.scrollToVisible === 'function') {
        window.bpp.scrollToVisible(el);
    } else {
        el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
}

// Adjust on window resize and scroll
window.addEventListener('resize', adjustSidebarPosition);
window.addEventListener('scroll', adjustSidebarPosition);

// Adjust after Foundation initializes
$(document).ready(function() {
    setTimeout(adjustSidebarPosition, 100);
    // Also relocate any messages that might have been added after DOM ready
    relocateMessages();
});

// Add CSS for spinner animation
var style = document.createElement('style');
style.textContent = '@keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }';
document.head.appendChild(style);

function executeMerge(mainAuthorId, duplicateAuthorId, candidateId, skipPbn, autoAssignDiscipline, useSubdiscipline, buttonId) {
    // Get button and card elements
    var button = document.getElementById(buttonId);
    var card = document.getElementById('duplicate-card-' + duplicateAuthorId);

    // Show spinner, disable button
    if (button) {
        button.disabled = true;
        button.querySelector('.button-text').style.display = 'none';
        button.querySelector('.spinner').style.display = 'inline';
    }

    // Build request data — use Autor PKs directly (template provides Autor PKs).
    var requestData = {
        'main_autor_id': mainAuthorId,
        'duplicate_autor_id': duplicateAuthorId
    };
    if (candidateId) {
        requestData['candidate_id'] = candidateId;
    }
    if (skipPbn) {
        requestData['skip_pbn'] = 'true';
    }
    if (autoAssignDiscipline) {
        requestData['auto_assign_discipline'] = 'true';
    }
    if (useSubdiscipline) {
        requestData['use_subdiscipline'] = 'true';
    }

    // Make AJAX call
    $.ajax({
        url: KONF.urlScal,
        type: 'POST',
        dataType: 'json',
        headers: {'X-CSRFToken': KONF.csrf},
        data: requestData,
        complete: function(xhr, status) {
            console.log('AJAX complete, status:', status, 'xhr:', xhr);

            var response = null;
            try {
                response = xhr.responseJSON || JSON.parse(xhr.responseText);
            } catch(e) {
                console.log('Failed to parse response:', e);
            }

            console.log('Parsed response:', response);

            if (response && response.success === true) {
                // Success - fade out the card
                console.log('Merge successful (success === true), fading out card');
                if (card) {
                    $(card).fadeOut(600, function() {
                        $(this).remove();

                        var countElement = document.querySelector('h3');
                        if (countElement && countElement.textContent.includes(t('mozliwe_duplikaty'))) {
                            var currentCount = parseInt(countElement.textContent.match(/\((\d+)\)/)[1]);
                            var newCount = currentCount - 1;
                            countElement.textContent = t('mozliwe_duplikaty') + ' (' + newCount + ')';

                            if (newCount === 0) {
                                setTimeout(function() {
                                    window.location.reload();
                                }, 500);
                            }
                        }
                    });
                }

                // Show success message with details
                if (channelsBroadcast && channelsBroadcast.addMessage) {
                    var message = t('scaleni');
                    if (response.result) {
                        if (response.result.total_updated) {
                            message += '\n• ' + t('publikacji_przeniesionych', {liczba: response.result.total_updated});
                        }
                        if (response.result.disciplines_transferred && response.result.disciplines_transferred.length > 0) {
                            message += '\n• ' + t('dyscyplin_przeniesionych', {liczba: response.result.disciplines_transferred.length});
                        }
                        if (response.result.warnings && response.result.warnings.length > 0) {
                            message += '\n• ' + t('ostrzezen', {liczba: response.result.warnings.length});
                        }
                    }
                    channelsBroadcast.addMessage({
                        cssClass: 'success',
                        text: message,
                        sound: false
                    });
                }
            } else {
                // Error from server
                console.log('Merge failed, response:', response);

                var errorMessage = t('blad_scalania_autorow') + '\n\n';

                if (!response) {
                    errorMessage += t('brak_odpowiedzi');
                } else if (response.success === false) {
                    if (response.error) {
                        errorMessage += response.error;
                    } else if (response.result && response.result.error) {
                        errorMessage += response.result.error;
                    } else {
                        errorMessage += t('operacja_success_false');
                    }
                } else if (response.error) {
                    errorMessage += response.error;
                } else {
                    errorMessage += t('nieoczekiwana_odpowiedz', {odpowiedz: JSON.stringify(response)});
                }

                if (card) {
                    var existingError = card.querySelector('.merge-error-alert');
                    if (existingError) {
                        existingError.remove();
                    }

                    var errorDiv = document.createElement('div');
                    errorDiv.className = 'callout alert merge-error-alert deduplikator-autorow__section-title';
                    // Komunikat pochodzi z serwera i może zawierać nazwy
                    // z bazy — wstawiamy go jako tekst, nie HTML.
                    var errorTitle = document.createElement('h5');
                    errorTitle.style.marginBottom = '10px';
                    errorTitle.textContent = t('blad_scalania');
                    var errorText = document.createElement('p');
                    errorText.style.marginBottom = '0';
                    errorText.style.whiteSpace = 'pre-line';
                    errorText.textContent = errorMessage;
                    errorDiv.appendChild(errorTitle);
                    errorDiv.appendChild(errorText);

                    var mainDiv = card.querySelector('.grid-x');
                    if (mainDiv) {
                        mainDiv.parentNode.insertBefore(errorDiv, mainDiv.nextSibling);
                    } else {
                        card.appendChild(errorDiv);
                    }

                    errorDiv.scrollIntoView({ behavior: 'smooth', block: 'center' });
                }

                if (channelsBroadcast && channelsBroadcast.addMessage) {
                    channelsBroadcast.addMessage({
                        cssClass: 'alert',
                        text: errorMessage.replace(/\n/g, ' '),
                        sound: true
                    });
                }

                if (button) {
                    button.disabled = false;
                    button.querySelector('.button-text').style.display = 'inline';
                    button.querySelector('.spinner').style.display = 'none';
                }
            }
        }
    });

    return false;
}

// Event delegation for merge actions (data-merge-action)
document.addEventListener('click', function(e) {
    var target = e.target.closest('[data-merge-action]');
    if (!target) return;

    var action = target.dataset.mergeAction;
    var mainAuthorId = target.dataset.mainAuthor;
    var duplicateAuthorId = target.dataset.duplicateAuthor;
    var candidateId = target.dataset.candidateId || null;

    var messages = {
        'standard': t('potwierdz_standard'),
        'with-discipline': t('potwierdz_z_dyscyplina'),
        'with-subdiscipline': t('potwierdz_z_subdyscyplina'),
        'no-pbn': t('potwierdz_bez_pbn')
    };

    if (!confirm(messages[action])) {
        e.preventDefault();
        return;
    }

    var skipPbn = (action === 'no-pbn');
    var autoAssignDiscipline = (action === 'with-discipline');
    var useSubdiscipline = (action === 'with-subdiscipline');

    executeMerge(mainAuthorId, duplicateAuthorId, candidateId, skipPbn,
        autoAssignDiscipline, useSubdiscipline, target.id);
    e.preventDefault();
});

// Event delegation for opening wydawnictwo (data-open-wydawnictwo)
document.addEventListener('click', function(e) {
    var target = e.target.closest('[data-open-wydawnictwo]');
    if (!target) return;

    var type = target.dataset.openWydawnictwo;
    var autorId = target.dataset.autorId;
    // 'autorzy_set.deleted_at = None' jest KONIECZNE: DjangoQL tłumaczy
    // 'autorzy_set.autor.id = N' na JOIN po SUROWEJ tabeli
    // bpp_wydawnictwo_*_autor i managera soft-delete nie pyta. Bez tego
    // deduplikator pokazywałby publikacje, na których autorstwo tego
    // autora zostało już skasowane — czyli dokładnie husk, który
    // deduplikator ma pomagać usuwać.
    var baseQuery = encodeURIComponent(
        'rok >= ' + target.dataset.rokOd + ' and rok <= ' +
        target.dataset.rokDo + ' and autorzy_set.autor.id = ' + autorId +
        ' and autorzy_set.deleted_at = None'
    );
    window.open('/admin/bpp/wydawnictwo_' + type + '/?q-l=on&q=' + baseQuery, '_blank');
    e.preventDefault();
});

// Autocomplete dla pola "Szukaj autora po nazwisku" - debounce 200ms,
// używa endpointu lastname_suggestions zwracającego top-10 nazwisk
// z pending DuplicateCandidate. Przy < 2 znakach lista jest czyszczona.
(function setupLastnameAutocomplete() {
    var input = document.getElementById('search_lastname');
    var datalist = document.getElementById('lastname-suggestions');
    if (!input || !datalist) return;

    var debounceTimer = null;
    var lastQuery = '';

    function setOptions(names) {
        while (datalist.firstChild) datalist.removeChild(datalist.firstChild);
        names.forEach(function(name) {
            var opt = document.createElement('option');
            opt.value = name;
            datalist.appendChild(opt);
        });
    }

    input.addEventListener('input', function() {
        var q = input.value.trim();
        if (q.length < 2) {
            setOptions([]);
            lastQuery = '';
            return;
        }
        if (q === lastQuery) return;
        lastQuery = q;

        clearTimeout(debounceTimer);
        debounceTimer = setTimeout(function() {
            fetch(KONF.urlPodpowiedziNazwisk + '?q=' + encodeURIComponent(q), {
                headers: { 'X-Requested-With': 'XMLHttpRequest' }
            })
            .then(function(r) { return r.json(); })
            .then(function(data) {
                if (data && Array.isArray(data.results)) {
                    setOptions(data.results);
                }
            })
            .catch(function(err) {
                console.error('Autocomplete failed:', err);
            });
        }, 200);
    });
})();

// Po usunięciu/scaleniu karty duplikatu — przelicz, czy "Scal wszystkie"
// mogą wrócić do stanu aktywnego (wszyscy pozostali kandydaci ≥ 50%).
// Działa przeciwnie też: jeśli ktoś usunie ostatni "dobry" wpis i zostały
// tylko niskoprocentowe, przyciski wracają w stan disabled.
var MIN_PEWNOSC_THRESHOLD = parseInt(KONF.minPewnosc, 10) || 50;
function refreshMergeAllAvailability() {
    var cards = document.querySelectorAll('[id^="duplicate-card-"]');
    if (cards.length === 0) return;

    var minPewnosc = 100;
    var lowConfidence = [];
    cards.forEach(function(card) {
        var p = parseInt(card.dataset.pewnosc, 10);
        if (isNaN(p)) return;
        if (p < minPewnosc) minPewnosc = p;
        if (p < MIN_PEWNOSC_THRESHOLD) {
            lowConfidence.push((card.dataset.authorName || t('autor')) + ' (' + p + '%)');
        }
    });

    var allowMergeAll = lowConfidence.length === 0;
    var buttons = document.querySelectorAll('[data-merge-all]');
    var group = document.querySelector('[data-low-confidence-names]');

    buttons.forEach(function(btn) {
        if (allowMergeAll) {
            btn.classList.remove('deduplikator-autorow__merge-all-btn--disabled');
            btn.removeAttribute('aria-disabled');
        } else {
            btn.classList.add('deduplikator-autorow__merge-all-btn--disabled');
            btn.setAttribute('aria-disabled', 'true');
        }
    });

    if (group) {
        if (allowMergeAll) {
            group.removeAttribute('data-low-confidence-names');
        } else {
            group.setAttribute('data-low-confidence-names', lowConfidence.join('||'));
        }
    } else if (!allowMergeAll && buttons.length > 0) {
        // Brak wrappera (przyciski były od początku aktywne) — dorzuć dataset
        // do najbliższego button-group, żeby alert mógł odczytać nazwiska.
        var bg = buttons[0].closest('.button-group');
        if (bg) bg.setAttribute('data-low-confidence-names', lowConfidence.join('||'));
    }
}

// Event delegation for "Nie są duplikatami" - AJAX with fadeOut
document.addEventListener('click', function(e) {
    var target = e.target.closest('[data-mark-not-duplicate]');
    if (!target) return;
    e.preventDefault();

    var kind = target.dataset.markNotDuplicate;
    var duplicateAuthorId = target.dataset.duplicateAuthor;
    var card = document.getElementById('duplicate-card-' + duplicateAuthorId);

    var url, payload;
    if (kind === 'candidate') {
        url = KONF.urlKandydatNieDuplikat;
        payload = { candidate_id: target.dataset.candidateId };
    } else {
        url = KONF.urlNieDuplikat;
        payload = { scientist_pk: target.dataset.scientistPk };
    }

    target.disabled = true;

    $.ajax({
        url: url,
        type: 'POST',
        dataType: 'json',
        headers: {
            'X-CSRFToken': KONF.csrf,
            'X-Requested-With': 'XMLHttpRequest'
        },
        data: payload,
        success: function(response) {
            if (response && response.success) {
                if (channelsBroadcast && channelsBroadcast.addMessage && response.message) {
                    channelsBroadcast.addMessage({
                        cssClass: 'success',
                        text: response.message,
                        sound: false
                    });
                }
                // Aktualizuj licznik nie-duplikatów w sidebarze
                var ndBadge = document.getElementById('not-duplicate-count');
                var ndText = document.getElementById('not-duplicate-count-text');
                if (ndBadge) {
                    var ndCount = parseInt(ndBadge.dataset.count || '0') + 1;
                    ndBadge.dataset.count = ndCount;
                    ndBadge.textContent = ndCount;
                }
                if (ndText) {
                    ndText.textContent = (parseInt(ndText.textContent) || 0) + 1;
                }
                if (card) {
                    $(card).fadeOut(400, function() {
                        $(this).remove();
                        var countElement = document.querySelector('.deduplikator-autorow__duplicates-title');
                        if (countElement) {
                            var match = countElement.textContent.match(/\((\d+)\)/);
                            if (match) {
                                var newCount = parseInt(match[1]) - 1;
                                countElement.textContent = t('mozliwe_duplikaty') + ' (' + newCount + ')';
                                if (newCount === 0) {
                                    setTimeout(function() { window.location.reload(); }, 500);
                                    return;
                                }
                            }
                        }
                        refreshMergeAllAvailability();
                    });
                }
            } else {
                target.disabled = false;
                var msg = (response && response.message) || t('operacja_nie_powiodla');
                if (channelsBroadcast && channelsBroadcast.addMessage) {
                    channelsBroadcast.addMessage({ cssClass: 'alert', text: msg, sound: true });
                } else {
                    alert(msg);
                }
            }
        },
        error: function(xhr) {
            target.disabled = false;
            var msg = t('blad_oznaczania');
            try {
                var resp = xhr.responseJSON || JSON.parse(xhr.responseText);
                if (resp && resp.message) msg = resp.message;
            } catch (err) { /* ignore parse */ }
            if (channelsBroadcast && channelsBroadcast.addMessage) {
                channelsBroadcast.addMessage({ cssClass: 'alert', text: msg, sound: true });
            } else {
                alert(msg);
            }
        }
    });
});

// Event delegation for delete author (data-delete-author)
document.addEventListener('click', function(e) {
    var target = e.target.closest('[data-delete-author]');
    if (!target) return;

    var authorId = target.dataset.deleteAuthor;
    if (!confirm(t('potwierdz_usuniecie'))) {
        e.preventDefault();
        return;
    }

    var form = document.createElement('form');
    form.method = 'POST';
    form.action = KONF.urlUsunAutora;

    var csrfToken = document.createElement('input');
    csrfToken.type = 'hidden';
    csrfToken.name = 'csrfmiddlewaretoken';
    csrfToken.value = KONF.csrf;
    form.appendChild(csrfToken);

    var authorIdInput = document.createElement('input');
    authorIdInput.type = 'hidden';
    authorIdInput.name = 'author_id';
    authorIdInput.value = authorId;
    form.appendChild(authorIdInput);

    document.body.appendChild(form);
    form.submit();
});

// Event delegation for merge all (data-merge-all)
document.addEventListener('click', function(e) {
    var target = e.target.closest('[data-merge-all]');
    if (!target) return;
    e.preventDefault();

    // Wyszarzony przycisk (są kandydaci z pewnością < 50%) -> komunikat,
    // zamiast uruchamiać scalanie zbiorcze.
    if (target.getAttribute('aria-disabled') === 'true') {
        var group = target.closest('[data-low-confidence-names]');
        var namesAttr = group ? group.dataset.lowConfidenceNames : '';
        var names = namesAttr ? namesAttr.split('||') : [];
        var listHtml = names.length
            ? '\n\n' + t('autorzy_ponizej_progu') + '\n  • ' + names.join('\n  • ')
            : '';
        alert(t('scalanie_zbiorcze_wylaczone', {lista: listHtml}));
        return;
    }

    var skipPbn = target.dataset.skipPbn === 'true';
    handleMergeAll(skipPbn);
});

function handleMergeAll(skipPbn) {
    // Collect all duplicate IDs
    var duplicateCards = document.querySelectorAll('[id^="duplicate-card-"]');
    var duplicateIds = [];
    var mainAuthorId = JSON.parse(
        document.getElementById('deduplikator-glowny-autor-id').textContent
    );
    if (mainAuthorId === null) {
        return false;
    }

    duplicateCards.forEach(function(card) {
        var id = card.id.replace('duplicate-card-', '');
        duplicateIds.push(id);
    });

    if (duplicateIds.length === 0) {
        alert(t('brak_duplikatow_do_scalenia'));
        return false;
    }

    // Confirmation
    var message = t('potwierdz_scal_wszystkie', {liczba: duplicateIds.length}) + '\n\n' +
        (skipPbn ? t('publikacje_nie_do_pbn') : t('publikacje_do_pbn')) + '\n\n' +
        t('zatrzymanie_na_bledzie') + '\n\n' +
        t('nie_mozna_cofnac');

    if (!confirm(message)) {
        return false;
    }

    // Show progress, disable buttons
    var progressCell = document.getElementById('merge-all-progress-cell');
    if (progressCell) {
        progressCell.removeAttribute('hidden');
        progressCell.style.display = '';
    }
    document.getElementById('merge-all-progress').style.display = 'block';
    document.getElementById('merge-all-btn').disabled = true;
    document.getElementById('merge-all-no-pbn-btn').disabled = true;

    // Disable all individual merge buttons too
    duplicateIds.forEach(function(id) {
        var btn1 = document.getElementById('merge-btn-' + id);
        var btn2 = document.getElementById('merge-no-pbn-btn-' + id);
        if (btn1) btn1.disabled = true;
        if (btn2) btn2.disabled = true;
    });

    // Process duplicates sequentially
    var current = 0;
    var total = duplicateIds.length;

    function mergeNext() {
        if (current >= total) {
            // All done - reload page
            window.location.reload();
            return;
        }

        var duplicateId = duplicateIds[current];
        current++;

        // Update progress
        document.getElementById('merge-progress-text').textContent = current + '/' + total;

        // Merge this duplicate
        $.ajax({
            url: KONF.urlScal,
            type: 'POST',
            dataType: 'json',
            headers: {'X-CSRFToken': KONF.csrf},
            data: {
                'main_autor_id': mainAuthorId,
                'duplicate_autor_id': duplicateId,
                'skip_pbn': skipPbn
            },
            complete: function(xhr, status) {
                var response = null;
                try {
                    response = xhr.responseJSON || JSON.parse(xhr.responseText);
                } catch(e) {
                    console.log('Failed to parse response:', e);
                }

                if (response && response.success === true) {
                    // Success - fade out card
                    var card = document.getElementById('duplicate-card-' + duplicateId);
                    if (card) {
                        $(card).fadeOut(400);
                    }
                    // Continue to next after short delay
                    setTimeout(mergeNext, 500);
                } else {
                    // Error - stop and show message
                    handleMergeAllError(response, duplicateId);
                }
            }
        });
    }

    function handleMergeAllError(response, duplicateId) {
        // Hide progress
        var progressCell = document.getElementById('merge-all-progress-cell');
        if (progressCell) {
            progressCell.setAttribute('hidden', '');
            progressCell.style.display = 'none';
        }
        document.getElementById('merge-all-progress').style.display = 'none';

        // Re-enable main buttons
        document.getElementById('merge-all-btn').disabled = false;
        document.getElementById('merge-all-no-pbn-btn').disabled = false;

        // Re-enable individual buttons for remaining duplicates
        for (var i = current; i < total; i++) {
            var id = duplicateIds[i];
            var btn1 = document.getElementById('merge-btn-' + id);
            var btn2 = document.getElementById('merge-no-pbn-btn-' + id);
            if (btn1) btn1.disabled = false;
            if (btn2) btn2.disabled = false;
        }

        // Build error message
        var errorMessage = t('blad_scalania_duplikatu', {id: duplicateId}) + '\n\n';
        if (response && response.error) {
            errorMessage += response.error;
        } else if (response && response.result && response.result.error) {
            errorMessage += response.result.error;
        } else {
            errorMessage += t('nieznany_blad');
        }

        errorMessage += '\n\n' + t('pomyslnie_scalono', {scalono: current - 1, wszystkich: total});

        alert(errorMessage);

        // Highlight the problematic card
        var card = document.getElementById('duplicate-card-' + duplicateId);
        if (card) {
            card.style.border = '3px solid red';
            card.scrollIntoView({ behavior: 'smooth', block: 'center' });
        }

        // Show error in notification system if available
        if (channelsBroadcast && channelsBroadcast.addMessage) {
            channelsBroadcast.addMessage({
                cssClass: 'alert',
                text: t('scalanie_zatrzymane', {scalono: current - 1, wszystkich: total}),
                sound: true
            });
        }
    }

    // Start merging
    mergeNext();

    return false;
}
