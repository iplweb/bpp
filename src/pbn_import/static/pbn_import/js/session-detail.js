/*
 * Szczegóły sesji importu z PBN (pbn_import:session_detail).
 * Przeniesione ze skryptów inline (CSP bez 'unsafe-inline').
 */
document.addEventListener('click', function(e) {
    var btn = e.target.closest('[data-action="toggle-details"]');
    if (btn) {
        e.preventDefault();
        var details = btn.parentElement.querySelector('.pbn-import__log-message-expanded');
        // Stan z arkusza (display: none w pbn_import.scss), nie z atrybutu
        // style — inaczej pierwsze kliknięcie nic nie pokazywało.
        if (getComputedStyle(details).display === 'none') {
            details.style.display = 'block';
            btn.textContent = 'Ukryj szczegóły';
        } else {
            details.style.display = 'none';
            btn.textContent = 'Pokaż szczegóły';
        }
    }
});
