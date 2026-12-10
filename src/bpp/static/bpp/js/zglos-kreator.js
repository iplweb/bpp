/*
 * Kreator zgłoszenia publikacji (zglos_publikacje/step_base.html):
 * przejścia okruszkami między krokami i ENTER = „Następny krok”.
 */
document.querySelectorAll('.wizard-bc-link').forEach(
    function(link) {
        link.addEventListener('click', function(e) {
            e.preventDefault();
            var step = this.dataset.step;
            var form = document.getElementById(
                'form-container'
            );
            var input = document.createElement('input');
            input.type = 'hidden';
            input.name = 'wizard_goto_step';
            input.value = step;
            form.appendChild(input);
            form.noValidate = true;
            form.submit();
        });
    }
);

// Fix ENTER key submitting with "Poprzedni krok" instead of "Następny krok"
// This only affects steps with form inputs (step 2+: dane, autorzy, etc.)
var form = document.getElementById('form-container');
var submitButton = document.getElementById('id-wizard-submit');
var prevButtons = document.querySelectorAll('button[name="wizard_goto_step"]');

if (form && submitButton && prevButtons.length > 0) {
    form.addEventListener('keydown', function(e) {
        // If ENTER is pressed in an input field
        if (e.key === 'Enter' && (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA' || e.target.tagName === 'SELECT')) {
            // Prevent default form submission
            e.preventDefault();
            // Click the submit button instead
            submitButton.click();
        }
    });
}
