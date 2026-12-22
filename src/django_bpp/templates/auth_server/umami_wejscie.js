// Panel Umami otwiera się tylko wtedy, gdy znajdzie w przeglądarce „token”.
// To jest atrapa: prawdziwy token dokleja nginx (django_bpp.umami_panel).
window.localStorage.setItem("umami.auth", JSON.stringify("bpp"));
window.location.replace("/umami/websites");
