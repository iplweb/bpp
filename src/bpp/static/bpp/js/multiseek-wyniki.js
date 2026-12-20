/*
 * Wyniki wyszukiwania (multiseek/common-results.html): wydruk (?print=1),
 * kopiowanie BibTeX, pokazywanie/przywracanie ręcznie usuniętych rekordów.
 */
if (queryDict.print == "1")
    window.print();

// BibTeX copy to clipboard functionality
function copyBibTeXToClipboard() {
    var preElement = document.querySelector('pre');
    var bibtexContent = preElement.textContent || preElement.innerText;
    var copyFeedback = document.getElementById('bibtex-copy-feedback');

    // Modern Clipboard API
    if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(bibtexContent).then(function() {
            showBibTeXCopyFeedback(copyFeedback);
        }, function(err) {
            fallbackBibTeXCopy(bibtexContent, copyFeedback);
        });
    } else {
        fallbackBibTeXCopy(bibtexContent, copyFeedback);
    }
}

function fallbackBibTeXCopy(content, feedbackElement) {
    // FD 669: msgid po polsku; po angielsku z katalogu jsi18n-en.js
    // (window.gettext). ``_`` lokalne — nie zasłania globalnych bibliotek.
    function _(tekst) {
        return window.gettext ? window.gettext(tekst) : tekst;
    }
    // Create temporary textarea for fallback copy
    var tempTextarea = document.createElement('textarea');
    tempTextarea.value = content;
    tempTextarea.style.position = 'fixed';
    tempTextarea.style.left = '-999999px';
    tempTextarea.style.top = '-999999px';
    document.body.appendChild(tempTextarea);

    tempTextarea.focus();
    tempTextarea.select();

    try {
        document.execCommand('copy');
        showBibTeXCopyFeedback(feedbackElement);
    } catch (err) {
        alert(_('Nie można skopiować do schowka. Proszę zaznacz tekst i skopiuj ręcznie (Ctrl+C).'));
    } finally {
        document.body.removeChild(tempTextarea);
    }
}

function showBibTeXCopyFeedback(feedbackElement) {
    feedbackElement.style.display = 'inline';
    setTimeout(function() {
        feedbackElement.style.display = 'none';
    }, 2000);
}

function togglePokaz() {
    $('#rekordy-usuniete').toggle();
}

// Event delegation handlers
document.addEventListener('click', function(e) {
    var elem;

    // Toggle pokaz
    elem = e.target.closest('[data-action="toggle-pokaz"]');
    if (elem) {
        e.preventDefault();
        togglePokaz();
        return;
    }

    // Copy BibTeX
    elem = e.target.closest('[data-action="copy-bibtex"]');
    if (elem) {
        e.preventDefault();
        copyBibTeXToClipboard();
        return;
    }

    // Remove from results
    elem = e.target.closest('[data-remove-result]');
    if (elem) {
        e.preventDefault();
        multiseek.removeFromResults(elem.dataset.removeResult);
        return;
    }

    // Restore result (re-add to results)
    elem = e.target.closest('[data-restore-result]');
    if (elem) {
        e.preventDefault();
        multiseek.removeFromResults(elem.dataset.restoreResult);
        return;
    }
});
