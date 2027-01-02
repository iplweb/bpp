// BPP JavaScript Bundle Entry Point
// This file imports all JavaScript dependencies in the correct order
// Built with esbuild
//
// NOTE: jQuery is bundled via --inject:jquery-shim.js which ensures
// window.$ and window.jQuery are set BEFORE any other modules execute.
// This is critical for UMD libraries like jquery-ui and Foundation.

// ===== 2. JQUERY PLUGINS =====
import 'jquery.cookie';
import 'jquery-ui/dist/jquery-ui.js';
import 'jinplace/js/jinplace.js';
import 'jquery-circle-progress';

// ===== 3. FOUNDATION =====
import 'what-input';
import 'foundation-sites';
import 'foundation-datepicker';
import 'foundation-datepicker/js/locales/foundation-datepicker.pl.js';

// ===== 4. HTMX =====
import htmx from 'htmx.org';
window.htmx = htmx;  // Export to window for inline scripts

// ===== 5. DATATABLES =====
import 'datatables.net';
import 'datatables.net-zf';

// ===== 6. SELECT2 =====
import select2 from 'select2';
import './select2-pl.js';  // Polish language (exports to window.select2PlLanguage)

// Ensure Select2 is attached to the global jQuery for django-autocomplete-light
select2(window.jQuery);

// Set Polish language for Select2 — tylko na polskiej stronie (FD 669:
// na <html lang="en"> zostają wbudowane angielskie teksty Select2).
if (document.documentElement.lang !== 'en') {
    window.jQuery.fn.select2.defaults.set('language', window.select2PlLanguage);
}

// ===== 7. MUSTACHE (for notifications) =====
// NOTE: Tone.js was removed from the bundle (~450 KB minified). It was only
// ever consumed by channels_broadcast's optional notifications-chime.js,
// which BPP does not load (enableChime() is never called; messages are sent
// with sound: false). If the chime is ever wanted, load Tone.js +
// notifications-chime.js as separate scripts per channels_broadcast docs.
import * as Mustache from '../../../../../.venv/lib/python/site-packages/channels_broadcast/static/channels_broadcast/js/mustache.js';
window.Mustache = Mustache;

// ===== 8. DJANGO LIBRARIES (from .venv) =====
// Paths relative to site-packages
import '../../../../../.venv/lib/python/site-packages/cookielaw/static/cookielaw/js/cookielaw.js';
// NOTE: multiseek.js must be loaded separately (not bundled) because it uses
// sloppy mode global function declarations that don't work in ES modules.
// It's loaded in multiseek/index.html template.
import '../../../../../.venv/lib/python/site-packages/session_security/static/session_security/script.js';
import '../../../../../.venv/lib/python/site-packages/dal/static/autocomplete_light/autocomplete_light.js';
// UWAGA: NIE importujemy vendored `dal/.../i18n/pl.js` — jego globalna
// deklaracja `var dalLoadLanguage` jest tree-shakowana przez esbuild (martwy,
// side-effect-free binding), przez co `autocomplete_light.js` rzuca cichy
// ReferenceError i DAL select2 traci polskie i18n. Zamiast tego lokalny
// wrapper eksportuje `dalLoadLanguage` na `window` (odporny na tree-shaking)
// i odtwarza ten sam side-effect (rejestracja `select2/i18n/pl` + event
// `dal-language-loaded`).
import './dal-i18n-pl.js';
import '../../../../../.venv/lib/python/site-packages/dal_select2/static/autocomplete_light/select2.js';
import './dal-blokada-podwojnego-tworzenia.js';

// ===== 9. DJANGO I18N (static file) =====
import './jsi18n-pl.js';
// FD 669: na stronie <html lang="en"> podmienia katalog na angielski.
import './jsi18n-en.js';

// ===== 10. BPP APPLICATION CODE =====
import './bpp.js';
import './form-handlers.js';
// Sekcja „Osiągnięcia (RAD-on)" na podstronie autora — auto-wire przy załadowaniu.
import './radon-profil.js';
// Kafle identyfikatorów autora — klik w kafel kopiuje wartość do schowka.
import './autor-identyfikatory.js';
// Przycisk „Udostępnij” na stronie pracy i autora (Web Share API albo menu).
import './przycisk-udostepnij.js';
// Przycisk dzielony „Edycja danych autora” na stronie autora (menu redakcji).
import './przycisk-edycji-autora.js';
// Lata w wyszukiwarce autora: zakres „od–do” kliknięciami (Ctrl/⌘ = pojedynczo).
import './zakres-lat.js';
// Eksport BibTeX/RIS: „Generuj” dopiero po zakończonej weryfikacji ALTCHA.
import './eksport-autora-altcha.js';
import '../../../../../.venv/lib/python/site-packages/channels_broadcast/static/channels_broadcast/js/notifications.js';

// ===== 11. GLOBAL EXPORTS =====
// NOTE: django-autocomplete-light's 'yl' namespace is patched via sed
// post-processing in Gruntfile.js (shell:patchBundle task) to ensure
// it's available globally for inline scripts.

// ===== 12. PREVENT TREE-SHAKING FOR HTML-USED OBJECTS =====
// These are used in HTML templates, so we need to prevent tree-shaking
void window.channelsBroadcast;
void window.Mustache;
