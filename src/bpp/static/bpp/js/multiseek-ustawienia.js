/*
 * Ustawienia dla multiseek.js — muszą być ustawione PRZED nim
 * (multiseek/index.html, results.html, live-results.html). Dane z atrybutów
 * data-* tego <script>:
 * data-jezyk (LANGUAGE_CODE) i data-csrf. saveForm()/submitEvent()
 * z multiseek.js czytają window.multiseekCSRFToken i wstawiają go jako pole
 * csrfmiddlewaretoken do POST-a (np. ./save_form/). Renderowanie
 * {{ csrf_token }} w szablonie ustawia też ciasteczko csrftoken. Bez tego
 * zapis formularza zwraca 403 CSRF — patrz FreshDesk #378.
 */
/* exported djangoLanguageCode, multiseekDateFormat, multiseekDateWeekStart,
   multiseekCSRFToken */
var djangoLanguageCode = document.currentScript.getAttribute("data-jezyk");
var multiseekDateFormat = "yyyy-mm-dd";
var multiseekDateWeekStart = 1;
var multiseekCSRFToken = document.currentScript.getAttribute("data-csrf");
