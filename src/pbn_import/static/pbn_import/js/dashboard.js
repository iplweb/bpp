/*
 * Panel importu z PBN (pbn_import:dashboard).
 * Przeniesione ze skryptu inline (CSP bez 'unsafe-inline'). Adres presetów
 * w data-presets-url (#preset-cards), placeholder Select2 w data-placeholder.
 */
// Store selected preset globally
let selectedPreset = null;

// Load presets
document.addEventListener('DOMContentLoaded', function() {
    // Re-initialize Foundation after dynamic content
    setTimeout(() => {
        $(document).foundation();
    }, 100);

    // Initialize Select2 for jednostka dropdown
    const jednostkaSelect = $('#jednostka_domyslna_select');
    jednostkaSelect.select2({
        language: 'pl',
        placeholder: jednostkaSelect.data('placeholder'),
        allowClear: true,
        width: '100%',
        dropdownParent: $('#import-config-modal')
    });

    // Bez kafelków presetów (trwa sesja / brak konfiguracji PBN) nie ma czego
    // ładować — wcześniej fetch leciał na próżno.
    const presetCards = document.getElementById('preset-cards');
    if (!presetCards) return;

    fetch(presetCards.dataset.presetsUrl)
        .then(response => response.json())
        .then(data => {
            const container = document.getElementById('preset-cards');
            if (!container) return;

            // Clear existing content
            while (container.firstChild) {
                container.removeChild(container.firstChild);
            }

            data.presets.forEach(preset => {
                const card = document.createElement('div');
                card.className = 'pbn-import__preset-card';
                card.dataset.presetId = preset.id;

                const iconDiv = document.createElement('div');
                iconDiv.className = 'pbn-import__preset-icon';
                const iconSpan = document.createElement('span');
                iconSpan.className = preset.icon;
                iconDiv.appendChild(iconSpan);

                const titleDiv = document.createElement('div');
                titleDiv.className = 'pbn-import__preset-title';
                titleDiv.textContent = preset.name;

                const descDiv = document.createElement('div');
                descDiv.className = 'pbn-import__preset-description';
                descDiv.textContent = preset.description;

                const actionsDiv = document.createElement('div');
                actionsDiv.className = 'pbn-import__preset-actions';
                const btn = document.createElement('button');
                btn.className = 'button small primary select-preset-btn';
                btn.textContent = 'Wybierz';
                btn.dataset.preset = JSON.stringify(preset);
                actionsDiv.appendChild(btn);

                card.appendChild(iconDiv);
                card.appendChild(titleDiv);
                card.appendChild(descDiv);
                card.appendChild(actionsDiv);

                container.appendChild(card);
            });

            // Add click handlers to buttons
            container.querySelectorAll('.select-preset-btn').forEach(btn => {
                btn.addEventListener('click', function(e) {
                    e.stopPropagation();

                    // Parse preset data
                    const preset = JSON.parse(this.dataset.preset);
                    selectedPreset = preset;

                    // Remove previous selection
                    container.querySelectorAll('.pbn-import__preset-card').forEach(c =>
                        c.classList.remove('pbn-import__preset-card--selected')
                    );

                    // Add selection to parent card
                    this.closest('.pbn-import__preset-card').classList.add('pbn-import__preset-card--selected');

                    // Apply preset configuration
                    if (preset && preset.config) {
                        applyPresetConfig(preset.config);
                    }

                    // Auto-open modal immediately
                    setTimeout(() => {
                        $('#import-config-modal').foundation('open');
                    }, 300);
                });
            });

            // Also allow clicking the card itself
            container.querySelectorAll('.pbn-import__preset-card').forEach(card => {
                card.addEventListener('click', function(e) {
                    // If not clicking the button, trigger button click
                    if (!e.target.closest('.select-preset-btn')) {
                        const btn = this.querySelector('.select-preset-btn');
                        if (btn) btn.click();
                    }
                });
            });
        })
        .catch(error => {
            console.error('Error loading presets:', error);
            const container = document.getElementById('preset-cards');
            if (container) {
                while (container.firstChild) {
                    container.removeChild(container.firstChild);
                }
                const errorDiv = document.createElement('div');
                errorDiv.className = 'callout alert';
                errorDiv.textContent = 'Błąd ładowania presetów';
                container.appendChild(errorDiv);
            }
        });
});

function applyPresetConfig(config) {
    const form = document.getElementById('import-config-form');
    if (!form) {
        console.error('Form not found');
        return;
    }

    // First, set all checkboxes to checked (default state)
    form.querySelectorAll('input[type="checkbox"][name]').forEach(cb => {
        cb.checked = true; // Default all to checked
    });

    // Now apply the preset configuration
    Object.keys(config).forEach(key => {
        if (key.startsWith('disable_')) {
            const fieldName = key.replace('disable_', '');
            const input = form.querySelector(`[name="${fieldName}"]`);
            if (input && input.type === 'checkbox') {
                input.checked = !config[key];
            } else {
                // Legacy: disable_<encja> dotyczy obu faz encji
                ['_download', '_process'].forEach(suffix => {
                    const phaseInput = form.querySelector(`[name="${fieldName}${suffix}"]`);
                    if (phaseInput && phaseInput.type === 'checkbox') {
                        phaseInput.checked = !config[key];
                    }
                });
            }
        } else if (key === 'delete_existing') {
            const input = form.querySelector('[name="delete_existing"]');
            if (input) input.checked = config[key];
        } else if (key === 'wydzial_domyslny_id') {
            const select = form.querySelector('[name="wydzial_domyslny_id"]');
            if (select) select.value = config[key];
        } else if (key === 'jednostka_domyslna_id') {
            const select = form.querySelector('[name="jednostka_domyslna_id"]');
            if (select) {
                select.value = config[key];
                // Trigger Select2 update
                $(select).trigger('change');
            }
        }
    });

    console.log('Preset applied:', config);
}

// Removed animations per user request

function toggleError(button) {
    var wrapper = button.closest('.pbn-import__session-item-wrapper');
    var errorDetails = wrapper.querySelector('.pbn-import__error-details');

    if (errorDetails.style.display === 'none' || errorDetails.style.display === '') {
        errorDetails.style.display = 'block';
        button.textContent = 'Ukryj';
    } else {
        errorDetails.style.display = 'none';
        button.textContent = 'Pokaż więcej';
    }

    return false;
}
