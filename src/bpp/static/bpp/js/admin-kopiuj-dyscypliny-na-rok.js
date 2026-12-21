/**
 * Kopiowanie dyscyplin autorów na kolejny rok: odznaczeni → ukryte pole\n * „wykluczeni” i liczba na przycisku „Zastosuj”.
 *
 * Dawniej skrypt inline w admin/bpp/autor_dyscyplina/kopiuj_na_kolejny_rok.html (ostra CSP, docs/deweloper/csp.md).
 */
// Odznaczeni na liście „Zostaną utworzone” → ukryte pole „wykluczeni”
// (jedno pole zamiast tysięcy) + liczba na przycisku „Zastosuj”.
// Delegacja na document: działa też dla wierszy doczytanych htmx-em.
document.addEventListener("change", function (evt) {
  if (!evt.target.classList.contains("kopia-wybor")) return;
  var odznaczeni = Array.from(
    document.querySelectorAll("input.kopia-wybor:not(:checked)")
  ).map(function (el) { return el.value; });
  document.getElementById("id_wykluczeni").value = odznaczeni.join(",");
  var razem = parseInt(
    document.getElementById("kopia-do-utworzenia").dataset.razem, 10
  );
  var przycisk = document.getElementById("kopia-zastosuj");
  var ile = razem - odznaczeni.length;
  przycisk.value = "✅ Zastosuj — utwórz " + ile;
  przycisk.disabled = ile === 0;
});
