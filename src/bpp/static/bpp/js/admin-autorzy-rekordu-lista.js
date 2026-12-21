/**
 * Lista autorów rekordu (wydawnictwo_*_autor, adminsortable2): usuwa zdublowane\n * paski wyników.
 *
 * Dawniej skrypt inline w admin/bpp/wydawnictwo_ciagle_autor/change_list.html (ostra CSP, docs/deweloper/csp.md).
 */
django.jQuery(document).ready(function () {
    var wyniki = django.jQuery(".grp-results");
    wyniki.last().remove();
    if (wyniki.length > 1) {
        wyniki[1].remove();
    }
});
