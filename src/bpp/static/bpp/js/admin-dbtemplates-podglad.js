/**
 * Szablony (dbtemplates): „Szybki podgląd” wysyła treść szablonu POST-em do okna podglądu.
 *
 * Dawniej skrypt inline w admin/dbtemplates/template/change_form.html (ostra CSP, docs/deweloper/csp.md).
 */
document.addEventListener('click', function(e) {
    var link = e.target.closest('[data-action="open-preview-window"]');
    if (!link) {
        return;
    }
    e.preventDefault();
    var contentElement = document.querySelector(link.dataset.contentSelector);
    var csrfElement = document.querySelector(
        'input[name="csrfmiddlewaretoken"]'
    );
    if (!contentElement || !csrfElement) {
        return;
    }
    var form = document.createElement('form');
    form.method = 'post';
    form.action = link.dataset.previewUrl;
    form.target = 'preview';
    [
        ['csrfmiddlewaretoken', csrfElement.value],
        ['template', contentElement.value]
    ].forEach(function(pair) {
        var input = document.createElement('input');
        input.type = 'hidden';
        input.name = pair[0];
        input.value = pair[1];
        form.appendChild(input);
    });
    document.body.appendChild(form);
    window.open('', 'preview', 'width=600,height=400');
    form.submit();
    document.body.removeChild(form);
});
