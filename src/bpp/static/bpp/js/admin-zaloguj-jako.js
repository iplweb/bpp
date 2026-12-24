/**
 * Formularz użytkownika: link „Zaloguj się jako” wysyła ukryty formularz #loginas-form.
 *
 * Dawniej skrypt inline w admin/bpp/bppuser/change_form.html (ostra CSP, docs/deweloper/csp.md).
 */
django.jQuery(function() {
      django.jQuery('#loginas-link').click(function() {
        django.jQuery('#loginas-form').submit();
        return false;
      });
    });
