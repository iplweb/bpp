/*
 * Strona pracy (browse/praca_tabela.html): BibTeX — pokaż/ukryj (pobranie
 * z /bpp/api/bibtex/<model>/<pk>/) i kopiowanie do schowka. Model i pk:
 * atrybuty data-model i data-pk przycisku #bibtex-toggle-btn.
 */
(function($) {
    $(document).ready(function() {
        var bibtexToggleBtn = $('#bibtex-toggle-btn');
        var bibtexContainer = $('#bibtex-container');
        var bibtexContent = $('#bibtex-content');
        var bibtexCopyBtn = $('#bibtex-copy-btn');
        var bibtexCopyFeedback = $('#bibtex-copy-feedback');
        var bibtexLoaded = false;

        // Toggle BibTeX display
        bibtexToggleBtn.click(function() {
            if (bibtexContainer.is(':visible')) {
                bibtexContainer.hide();
                bibtexToggleBtn.text('📋 Pokaż BibTeX');
            } else {
                if (!bibtexLoaded) {
                    // Load BibTeX via AJAX
                    loadBibTeX();
                } else {
                    bibtexContainer.show();
                    bibtexToggleBtn.text('📋 Ukryj BibTeX');
                }
            }
        });

        // Copy to clipboard functionality
        bibtexCopyBtn.click(function() {
            copyToClipboard();
        });

        function loadBibTeX() {
            bibtexToggleBtn.prop('disabled', true).text('⏳ Ładowanie...');

            // Extract model and pk from the current page
            var modelName = bibtexToggleBtn.data('model');
            var pk = bibtexToggleBtn.data('pk');

            var url = '/bpp/api/bibtex/' + modelName + '/' + pk + '/';

            $.ajax({
                url: url,
                type: 'GET',
                dataType: 'json',
                success: function(data) {
                    bibtexContent.val(data.bibtex);
                    bibtexContainer.show();
                    bibtexToggleBtn.text('📋 Ukryj BibTeX');
                    bibtexCopyBtn.show();
                    bibtexLoaded = true;

                    // Auto-resize textarea to content
                    autoResizeTextarea();
                },
                error: function(xhr, status, error) {
                    var errorMsg = 'Błąd podczas pobierania BibTeX';
                    if (xhr.responseJSON && xhr.responseJSON.error) {
                        errorMsg += ': ' + xhr.responseJSON.error;
                    }
                    bibtexContent.val(errorMsg);
                    bibtexContainer.show();
                    bibtexToggleBtn.text('📋 Ukryj BibTeX (błąd)');
                },
                complete: function() {
                    bibtexToggleBtn.prop('disabled', false);
                }
            });
        }

        function autoResizeTextarea() {
            var lines = bibtexContent.val().split('\n').length;
            var minHeight = 200;
            var lineHeight = 16;
            var newHeight = Math.max(minHeight, (lines + 1) * lineHeight);
            bibtexContent.css('height', newHeight + 'px');
        }

        function copyToClipboard() {
            // Modern Clipboard API
            if (navigator.clipboard && window.isSecureContext) {
                navigator.clipboard.writeText(bibtexContent.val()).then(function() {
                    showCopyFeedback();
                }, function(err) {
                    fallbackCopy();
                });
            } else {
                fallbackCopy();
            }
        }

        function fallbackCopy() {
            // Fallback for older browsers
            bibtexContent.select();
            bibtexContent[0].setSelectionRange(0, 99999); // For mobile devices

            try {
                document.execCommand('copy');
                showCopyFeedback();
            } catch (err) {
                alert('Nie można skopiować do schowka. Proszę zaznacz tekst i skopiuj ręcznie (Ctrl+C).');
            }
        }

        function showCopyFeedback() {
            bibtexCopyFeedback.show();
            setTimeout(function() {
                bibtexCopyFeedback.fadeOut();
            }, 2000);
        }
    });
})(jQuery || django.jQuery || $);
