/*
 * Wyszukiwarka (multiseek/index.html): wysyłanie zapytania (podgląd
 * w ramce / pełne wyniki) i obsługa przycisków formularza.
 */
/*
 * Ukryte pole z tokenem CSRF dla POST-ów do ./results/ i ./live-results/.
 * multiseek.csrfToken() bierze token z data-csrf (multiseek-ustawienia.js),
 * z pola csrfmiddlewaretoken na stronie albo z ciasteczka csrftoken.
 */
function poleTokenuCsrf() {
    return $("<input/>").attr({
        type: "hidden",
        name: "csrfmiddlewaretoken",
        value: multiseek.csrfToken()
    });
}

function submitEvent(button) {
    var value = formAsJSON();

    var form = $("<form/>").attr({
        method: "post",
        action: "./live-results/",
        "data-bez-blokady": "",
        target: "list_frame"
    }).append($("<input/>").attr('name', 'json').attr({"value": value}))
        .append(poleTokenuCsrf());

    $("body").append(form);

    form.submit().remove();
}


function submitEventMine(button) {
    var value = formAsJSON();

    var form = $("<form/>").attr({
        method: "post",
        action: "./results/",
        "data-bez-blokady": ""
    }).append($("<input/>").attr('name', 'json').attr({"value": value}))
        .append(poleTokenuCsrf());

    $("body").append(form);

    form.submit().remove();
}

// Event delegation handlers
document.addEventListener('click', function(e) {
    var btn;

    // Submit to results page
    btn = e.target.closest('[data-action="submit-mine"]');
    if (btn) {
        e.preventDefault();
        submitEventMine(btn);
        return;
    }

    // Submit to live results
    btn = e.target.closest('[data-action="submit-live"]');
    if (btn) {
        e.preventDefault();
        submitEvent(btn);
        return;
    }

    // Reset form
    // (data-confirm is handled globally by event-handlers.js)
    btn = e.target.closest('[data-action="reset-form"]');
    if (btn) {
        e.preventDefault();
        resetMultiseekTitle(btn);
        return;
    }

    // Save form
    btn = e.target.closest('[data-action="save-form"]');
    if (btn) {
        e.preventDefault();
        zamknijMenuFormularza();
        saveForm(btn);
        return;
    }

    // Load form
    btn = e.target.closest('[data-load-form-id]');
    if (btn) {
        e.preventDefault();
        // Wczytanie zmienia sesję — multiseek.js wysyła POST z tokenem CSRF.
        multiseek.loadFormById(btn.dataset.loadFormId);
        return;
    }

    // Show form as DjangoQL query
    btn = e.target.closest('[data-action="to-djangoql"]');
    if (btn) {
        e.preventDefault();
        zamknijMenuFormularza();
        openDjangoqlDrawer();
        return;
    }

    // Copy DjangoQL query to clipboard
    btn = e.target.closest('#djangoqlCopy');
    if (btn) {
        e.preventDefault();
        copyDjangoqlQuery(btn);
        return;
    }
});

function zamknijMenuFormularza() {
    var menu = $("#multiseek-form-menu");
    if (menu.length) {
        menu.foundation("close");
    }
}

function getCsrfToken() {
    var el = document.querySelector('input[name="csrfmiddlewaretoken"]');
    return el ? el.value : '';
}

function openDjangoqlDrawer() {
    var queryEl = document.getElementById('djangoqlPretty');
    if (!queryEl) { return; }  // drawer niedostepny dla tego usera
    var payload = formAsJSON();  // JSON string
    var body = new URLSearchParams();
    body.append('json', payload);
    fetch('./do-djangoql/', {
        method: 'POST',
        headers: {
            'X-CSRFToken': getCsrfToken(),
            'Content-Type': 'application/x-www-form-urlencoded'
        },
        body: body.toString()
    }).then(function (r) {
        if (!r.ok) {
            // Serwer zwraca czytelny komunikat w polu "error" (np. formularz
            // ma za dużo warunków); w razie jego braku — sam kod HTTP.
            return r.json().catch(function () { return {}; }).then(function (d) {
                throw new Error((d && d.error) || ('HTTP ' + r.status));
            });
        }
        return r.json();
    }).then(function (data) {
        if (window.djangoqlRenderPretty) {
            window.djangoqlRenderPretty(data.query || '');
        }
        document.getElementById('djangoqlOpenEditor').href = data.editor_url;
        var w = document.getElementById('djangoqlWarnings');
        w.innerHTML = '';
        if (data.warnings && data.warnings.length) {
            var strong = document.createElement('strong');
            strong.textContent = 'Uwaga — pominięto warunki:';
            w.appendChild(strong);
            var ul = document.createElement('ul');
            data.warnings.forEach(function (s) {
                var li = document.createElement('li');
                li.textContent = s;       // text node -> escaped
                ul.appendChild(li);
            });
            w.appendChild(ul);
            w.style.display = '';
        } else {
            w.style.display = 'none';
        }
        var copyBtn = document.getElementById('djangoqlCopy');
        if (copyBtn) { copyBtn.classList.remove('success'); }
        $('#djangoqlDrawer').foundation('open');
    }).catch(function (err) {
        alert('Nie udało się przetłumaczyć formularza: ' + err.message);
    });
}

function copyDjangoqlQuery(btn) {
    var pre = document.getElementById('djangoqlPretty');
    var raw = document.getElementById('djangoqlQueryRaw');
    var text = (pre && pre.textContent) || (raw && raw.value) || '';
    if (!text) { return; }
    navigator.clipboard.writeText(text).then(function () {
        btn.classList.add('success');
    });
}
