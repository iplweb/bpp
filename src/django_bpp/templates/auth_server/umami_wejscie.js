// Panel Umami otwiera się tylko wtedy, gdy znajdzie w przeglądarce „token”.
// To jest atrapa: prawdziwy token dokleja nginx (django_bpp.umami_panel).
window.localStorage.setItem("umami.auth", JSON.stringify("bpp"));
// Domyślnie po polsku; język wybrany w panelu zostaje.
if (!window.localStorage.getItem("umami.locale")) {
  window.localStorage.setItem("umami.locale", JSON.stringify("pl-PL"));
}
window.location.replace("/umami/websites");
