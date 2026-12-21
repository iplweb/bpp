/*
 * Szczegóły elementu kolejki eksportu do PBN.
 * Przeniesione ze skryptów inline (CSP bez 'unsafe-inline'). Ładowane z defer;
 * teksty komunikatów w data-* elementu #pbn-export-detail-teksty.
 */

// Simple JSON syntax highlighting
document.addEventListener('DOMContentLoaded', function() {
    document.querySelectorAll('.json-highlight').forEach(function(element) {
        var json = element.textContent;
        try {
            // Re-parse and format to ensure it's valid JSON
            var parsed = JSON.parse(json);
            var formatted = JSON.stringify(parsed, null, 2);

            // Apply syntax highlighting with better visibility
            var highlighted = formatted
                .replace(/&/g, '&amp;')
                .replace(/</g, '&lt;')
                .replace(/>/g, '&gt;')
                .replace(/("(\\u[a-zA-Z0-9]{4}|\\[^u]|[^\\"])*"(\s*:)?|\b(true|false|null)\b|-?\d+(?:\.\d*)?(?:[eE][+\-]?\d+)?)/g, function (match) {
                    var cls = 'number';
                    if (/^"/.test(match)) {
                        if (/:$/.test(match)) {
                            cls = 'key';
                            // Remove the trailing colon for the key
                            match = match.slice(0, -1);
                            return '<span class="json-highlight__key">' + match + '</span>:';
                        } else {
                            cls = 'string';
                            return '<span class="json-highlight__string">' + match + '</span>';
                        }
                    } else if (/true|false/.test(match)) {
                        cls = 'boolean';
                        return '<span class="json-highlight__boolean">' + match + '</span>';
                    } else if (/null/.test(match)) {
                        cls = 'null';
                        return '<span class="json-highlight__null">' + match + '</span>';
                    }
                    return '<span class="json-highlight__number">' + match + '</span>';
                });

            element.textContent = '';
            // xss-ok: JSON escapowany (&, <, >) przed podświetleniem
            element.insertAdjacentHTML('beforeend', highlighted);
        } catch (e) {
            // If parsing fails, leave as is
            console.error('Failed to parse JSON for highlighting:', e);
        }
    });
});

(function() {
    var teksty = document.getElementById('pbn-export-detail-teksty');
    if (!teksty) return;
    teksty = teksty.dataset;
    // Simplified copy to clipboard - reads directly from hidden fields (Safari compatible)
    document.querySelectorAll('.copy-to-clipboard-btn').forEach(function(btn) {
        btn.addEventListener('click', function() {
            var sourceId = this.getAttribute('data-source-id');
            var sourceField = document.getElementById(sourceId);
            var button = this;
            var originalText = button.textContent;
            var originalClasses = button.className;

            if (!sourceField || !sourceField.value) {
                alert(teksty.brakDoSkopiowania);
                return;
            }

            // Select and copy - synchronous operation within user gesture (Safari compatible)
            sourceField.select();
            sourceField.setSelectionRange(0, 99999); // For mobile devices

            try {
                document.execCommand('copy');

                // Show success
                button.textContent = teksty.skopiowano;
                button.classList.add('success');
                button.classList.remove('secondary', 'warning', 'info');

                setTimeout(function() {
                    button.textContent = originalText;
                    button.className = originalClasses;
                }, 2000);
            } catch (err) {
                console.error('Copy failed: ', err);
                alert(teksty.nieSkopiowano);
            }

            // Deselect
            if (window.getSelection) {
                window.getSelection().removeAllRanges();
            }
        });
    });

    // Download file button handler - reads directly from hidden field
    document.querySelectorAll('.download-file-btn').forEach(function(btn) {
        btn.addEventListener('click', function() {
            var sourceId = this.getAttribute('data-source-id');
            var sourceField = document.getElementById(sourceId);
            var filename = this.getAttribute('data-filename');
            var button = this;
            var originalText = button.textContent;
            var originalClasses = button.className;

            if (!sourceField || !sourceField.value) {
                alert(teksty.brakDoPobrania);
                return;
            }

            // Create a Blob from the text
            var blob = new Blob([sourceField.value], { type: 'application/json' });
            var downloadUrl = window.URL.createObjectURL(blob);

            // Create a temporary anchor element and trigger download
            var tempLink = document.createElement('a');
            tempLink.href = downloadUrl;
            tempLink.setAttribute('download', filename);
            document.body.appendChild(tempLink);
            tempLink.click();
            document.body.removeChild(tempLink);

            // Clean up the object URL
            window.URL.revokeObjectURL(downloadUrl);

            // Show success
            button.textContent = teksty.pobrano;
            button.classList.add('success');
            button.classList.remove('secondary');

            setTimeout(function() {
                button.textContent = originalText;
                button.className = originalClasses;
            }, 2000);
        });
    });
})();


function toggleKomunikatView() {
    var formatted = document.getElementById('formatted-messages');
    var raw = document.getElementById('raw-messages');

    if (formatted.style.display === 'none') {
        formatted.style.display = 'block';
        raw.style.display = 'none';
    } else {
        formatted.style.display = 'none';
        raw.style.display = 'block';
    }
}
document.addEventListener('click', function(e) {
    if (e.target.closest('[data-action="toggle-komunikat-view"]')) {
        e.preventDefault();
        toggleKomunikatView();
    }
});
