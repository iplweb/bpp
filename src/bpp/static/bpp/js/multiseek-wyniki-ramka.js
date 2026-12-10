/*
 * Wyszukiwarka (multiseek/index.html): ramka podglądu wyników (wysokość
 * iframe), czyszczenie tytułu zapytania. Adres zmiany tytułu: data-url-tytulu
 * na <iframe id="if">.
 */
function resetMultiseekTitle(form) {
    $.ajax({
        method: 'POST',
        url: document.getElementById('if').getAttribute('data-url-tytulu'),
        data: {'value': '', csrfmiddlewaretoken: multiseek.csrfToken()},
        success: function () {
            return resetForm(form);
        }
    });
}

// Global variables to track listeners and observers
var iframeLoadHandler = null;
var iframeMutationObserver = null;
var isIframeInitialized = false;
var adjustHeightTimeout = null;

function adjustIframeHeight() {
    var iframe = document.getElementById('if');

    if (iframe) {
        try {
            // CRITICAL: Reset iframe height to auto BEFORE measuring content
            // This prevents cumulative growth
            iframe.style.height = 'auto';

            // Access iframe content (only works for same-origin)
            var iframeDoc = iframe.contentDocument || iframe.contentWindow.document;
            if (iframeDoc) {
                // Force a reflow to ensure the auto height is applied
                void iframe.offsetHeight;

                // Look for the end-of-content marker
                var endMarker = iframeDoc.getElementById('end-of-content');

                if (endMarker) {
                    // Get the absolute position of the marker from top of document
                    var contentHeight = endMarker.offsetTop + endMarker.offsetHeight;
                    // Add a small buffer for any margins/padding
                    contentHeight += 20;

                    // Set the iframe height to match content
                    iframe.style.height = contentHeight + 'px';
                } else {
                    // Fallback to old method if marker not found
                    var contentHeight = Math.max(
                        iframeDoc.body.scrollHeight,
                        iframeDoc.body.offsetHeight,
                        iframeDoc.documentElement.scrollHeight,
                        iframeDoc.documentElement.offsetHeight
                    );
                    contentHeight += 20;
                    iframe.style.height = contentHeight + 'px';
                }
            }
        } catch (e) {
            // Cross-origin or access denied - set a default height
            console.log('Cannot access iframe content:', e);
            iframe.style.height = '600px';
        }
    }
}

// Function to setup iframe height adjustment after its document is ready
function setupIframeHeightAdjustment() {
    var iframe = document.getElementById('if');

    if (!iframe) return;

    // Remove old load event listener if it exists
    if (iframeLoadHandler) {
        iframe.removeEventListener('load', iframeLoadHandler);
        iframeLoadHandler = null;
    }

    // Disconnect old mutation observer if it exists
    if (iframeMutationObserver) {
        iframeMutationObserver.disconnect();
        iframeMutationObserver = null;
    }

    // Create new load handler
    iframeLoadHandler = function() {
        // Wait for iframe's document.ready
        try {
            var iframeWindow = iframe.contentWindow;
            if (iframeWindow && iframeWindow.$) {
                // Use jQuery from iframe if available
                iframeWindow.$(iframeWindow.document).ready(function() {
                    adjustIframeHeight();
                });
            } else if (iframeWindow && iframeWindow.document) {
                // Fallback to DOMContentLoaded if jQuery not available in iframe
                if (iframeWindow.document.readyState === 'complete' ||
                    iframeWindow.document.readyState === 'interactive') {
                    // Document already loaded
                    adjustIframeHeight();
                } else {
                    iframeWindow.document.addEventListener('DOMContentLoaded', function() {
                        adjustIframeHeight();
                    });
                }
            }
        } catch (e) {
            // If we can't access iframe content, adjust after a delay
            setTimeout(adjustIframeHeight, 100);
        }

        // Setup mutation observer for content changes (inside load handler to ensure document is ready)
        try {
            var iframeDoc = iframe.contentDocument || iframe.contentWindow.document;
            if (iframeDoc && window.MutationObserver) {
                // Disconnect any existing observer first
                if (iframeMutationObserver) {
                    iframeMutationObserver.disconnect();
                }

                iframeMutationObserver = new MutationObserver(function(mutations) {
                    // Debounce the height adjustment to prevent rapid successive calls
                    if (adjustHeightTimeout) {
                        clearTimeout(adjustHeightTimeout);
                    }
                    adjustHeightTimeout = setTimeout(function() {
                        adjustIframeHeight();
                    }, 50);
                });

                iframeMutationObserver.observe(iframeDoc.body, {
                    childList: true,
                    subtree: true,
                    attributes: false, // Don't watch attribute changes to reduce calls
                    characterData: false // Don't watch text changes to reduce calls
                });
            }
        } catch (e) {
            // Can't access iframe content for mutation observer
        }
    };

    // Add the new load event listener
    iframe.addEventListener('load', iframeLoadHandler);

    // If iframe is already loaded, call the handler directly
    try {
        if (iframe.contentDocument && iframe.contentDocument.readyState === 'complete') {
            iframeLoadHandler();
        }
    } catch (e) {
        // Can't access iframe
    }
}

// Initialize only once when main document is ready
document.addEventListener('DOMContentLoaded', function() {
    if (!isIframeInitialized) {
        setupIframeHeightAdjustment();
        adjustIframeHeight();
        isIframeInitialized = true;
    }
});

// Re-setup when iframe content changes (after form submissions)
$(document).ready(function() {
    $('#sendQueryButton, #multiseek-szukaj').on('click', function() {
        setTimeout(function() {
            setupIframeHeightAdjustment();
        }, 100);
    });
});

// Adjust iframe height on window resize
window.addEventListener('resize', adjustIframeHeight);
