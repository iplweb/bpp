"""bin/ci/check-xss-sinki.py: reguła pre-commit wykrywająca wstawianie danych
jako HTML."""

import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path

import pytest

_SCIEZKA = Path(__file__).resolve().parents[3] / "bin" / "ci" / "check-xss-sinki.py"
if not _SCIEZKA.exists():
    # Obraz test-runnera w CI ma tylko src/, bez bin/; sam skrypt biegnie
    # w jobie „Lint changed files”.
    pytest.skip("bin/ not available in this environment", allow_module_level=True)
_spec = importlib.util.spec_from_file_location("check_xss_sinki", _SCIEZKA)
modul = importlib.util.module_from_spec(_spec)
# @dataclass szuka modułu w sys.modules.
sys.modules[_spec.name] = modul
_spec.loader.exec_module(modul)


def reguly(plik, tekst):
    trafienia, _ = modul.sprawdz_tekst(plik, tekst)
    return [t.regula for t in trafienia]


@pytest.mark.parametrize(
    ("kod", "oczekiwane"),
    [
        ("el.innerHTML = dane.nazwa;", ["J1"]),
        ("el.innerHTML += '<b>' + x + '</b>';", ["J1"]),
        ("el.outerHTML = `<p>${x}</p>`;", ["J1"]),
        ("el.innerHTML =\n    nazwa;", ["J1"]),
        ("el.innerHTML = '';", []),
        ("el.innerHTML = '<span class=\"fi-loop\"></span>';", []),
        ("el.innerHTML = `<p>stały</p>`;", []),
        ("if (el.innerHTML == x) {}", []),
        ("el.insertAdjacentHTML('beforeend', html);", ["J2"]),
        ("el.insertAdjacentHTML('beforeend', '<hr>');", []),
        ("$('#x').html(dane);", ["J3"]),
        ("$('#x').html('<i class=\"fi-x\"></i> Czekaj');", []),
        ("var h = $('#x').html();", []),
        ("$('<option/>').html(gettext('and'));", []),
        ("$('#x').text(dane);", []),
        ("$('ul').append('<li>' + nazwa + '</li>');", ["J4"]),
        ("$('ul').append(`<li>${nazwa}</li>`);", ["J4"]),
        ("$('ul').append($('<li>').text(a + b));", []),
        ("$('ul').append(element);", []),
        ("var e = $('<a href=\"' + url + '\">');", ["J5"]),
        ("var e = $('#wiersz-' + id);", []),
        ("$(el).select2({escapeMarkup: function(m) { return m; }});", ["J6"]),
        ("$(el).select2({escapeMarkup: m => m});", ["J6"]),
        ("$(el).select2({escapeMarkup: m => escape(m)});", []),
        ("document.write(x);", ["J7"]),
        (
            "columns: [{render: function (data) {\n"
            "    return '<a>' + data + '</a>';\n}}]",
            ["J8"],
        ),
        ("columns: [{render: function (data) {\n    return data;\n}}]", []),
        ("el.setAttribute('data-html', '');", ["J10"]),
        ("// el.innerHTML = dane;", []),
        (" * el.innerHTML = dane;", []),
    ],
)
def test_reguly_js(kod, oczekiwane):
    assert reguly("src/app/static/app/x.js", kod) == oczekiwane


@pytest.mark.parametrize(
    ("kod", "oczekiwane"),
    [
        ("<p>{{ opis|safe }}</p>", ["T1"]),
        ("{% autoescape off %}{{ x }}{% endautoescape %}", ["T1"]),
        ("<p>{{ opis|safe_tytul }}</p>", []),
        ("<p>{{ opis }}</p>", []),
        ("<script>\nvar n = '{{ nazwa }}';\n</script>", ["T2"]),
        ("<script>\nvar n = '{{ nazwa|escapejs }}';\n</script>", []),
        ("<script>\nvar n = {{ obiekt.pk }};\n</script>", []),
        # jsonify (bpp.templatetags.prace) escapuje <, >, & dla <script>.
        ("<script>\nvar d = {{ dane|jsonify }};\n</script>", []),
        ("<script>\nvar t = '{{ csrf_token }}';\n</script>", []),
        ('<script type="application/json">\n{"a": "{{ x }}"}\n</script>', []),
        ('<script type="text/javascript">\nel.innerHTML = x;\n</script>', ["J1"]),
        ("el.innerHTML = x;", []),  # poza <script> to zwykły tekst
        ('<button onclick="usun(\'{{ nazwa }}\')">', ["T3"]),
        ('<button onclick="usun({{ obiekt.pk }})">', []),
        ('<a href="javascript:pokaz(\'{{ x }}\')">', ["T3"]),
        ("<div hx-vals='{\"t\": \"{{ tytul }}\"}'>", ["T3"]),
        ("<div hx-headers='{\"X-CSRFToken\": \"{{ csrf_token }}\"}'>", []),
        ('<a href="{{ autor.www }}">', ["T4"]),
        ('<a href="{{ autor.www|bezpieczny_url }}">', []),
        ('<a href="{{ autor.get_absolute_url }}">', []),
        ('<select data-html="true">', ["J10"]),
        ("{# el.innerHTML = x; {{ y|safe }} #}", []),
    ],
)
def test_reguly_szablonow(kod, oczekiwane):
    assert reguly("src/app/templates/app/x.html", kod) == oczekiwane


@pytest.mark.parametrize(
    ("kod", "oczekiwane"),
    [
        ("x = mark_safe(f'<b>{nazwa}</b>')", ["P1"]),
        ("x = mark_safe(html)", ["P1"]),
        ("x = mark_safe('<br>' + nazwa)", ["P1"]),
        ("x = mark_safe(\n    tekst\n)", ["P1"]),
        ("x = mark_safe('<br>')", []),
        ("x = mark_safe(_('Stały <b>tekst</b>'))", []),
        ("x = mark_safe('<br>' '<hr>')", []),
        ("x = format_html(f'<b>{nazwa}</b>')", ["P2"]),
        ("x = format_html(szablon, nazwa)", ["P2"]),
        ("x = format_html('<b>{}</b>', nazwa)", []),
        ("return HttpResponse(f'<p>{nazwa}</p>')", ["P3"]),
        ("return HttpResponse('ok')", []),
        ('widget = Select(attrs={"data-html": True})', ["J10"]),
        ("# mark_safe(html)", []),
        ("from django.utils.safestring import mark_safe", []),
    ],
)
def test_reguly_pythona(kod, oczekiwane):
    assert reguly("src/app/views.py", kod) == oczekiwane


@pytest.mark.parametrize(
    ("plik", "kod"),
    [
        ("x.js", "el.innerHTML = html; // xss-ok: html z sanitize() wyżej"),
        ("x.js", "// xss-ok: stały szablon, bez danych\nel.innerHTML = html;"),
        ("x.js", "el.innerHTML = html; // bezpieczne-html: wynik DOMPurify"),
        (
            "x.html",
            "{# xss-ok: opis oczyszczony przez nh3 #}\n<p>{{ opis|safe }}</p>",
        ),
        ("x.py", "x = mark_safe(html)  # xss-ok: escape() na wejściu"),
    ],
)
def test_wyjatek_z_powodem(plik, kod):
    trafienia, bledy = modul.sprawdz_tekst("src/app/" + plik, kod)
    assert trafienia == [] and bledy == []


@pytest.mark.parametrize(
    "kod",
    ["el.innerHTML = html; // xss-ok", "el.innerHTML = html; // xss-ok: bo tak"],
)
def test_wyjatek_bez_powodu_to_blad(kod):
    trafienia, bledy = modul.sprawdz_tekst("src/app/x.js", kod)
    assert [t.regula for t in trafienia] == ["J1"]
    assert [b.linia for b in bledy] == [1]


def test_wyjatek_nie_dziala_dwie_linie_nizej():
    kod = "// xss-ok: stały szablon, bez danych\n\nel.innerHTML = html;"
    assert reguly("src/app/x.js", kod) == ["J1"]


def test_odcisk_nie_zalezy_od_wciec_i_numeru_linii():
    a, _ = modul.sprawdz_tekst("p.js", "el.innerHTML = x;")
    b, _ = modul.sprawdz_tekst("p.js", "\n\n    el.innerHTML   =  x;")
    assert a[0].odcisk == b[0].odcisk
    assert a[0].linia != b[0].linia


def test_numer_linii_jak_w_edytorze_mimo_separatorow_unicode():
    # U+2028 w literale nie jest końcem linii dla edytora ani dla Pythona.
    kod = 'x = "\u2028"\n# xss-ok: stała z kodu, bez danych\nreturn mark_safe(y)\n'
    assert reguly("src/app/x.py", kod) == []
    trafienia, _ = modul.sprawdz_tekst("src/app/x.py", 'x = "\u2028"\nmark_safe(y)')
    assert trafienia[0].linia == 2


def test_baseline_przepuszcza_istniejace_i_lapie_nowe(tmp_path):
    stare, _ = modul.sprawdz_tekst("p.js", "el.innerHTML = x;")
    plik = tmp_path / "baseline.json"
    modul.zapisz_baseline(stare, plik)
    baseline = modul.wczytaj_baseline(plik)
    assert json.loads(plik.read_text())["wpisy"][0]["liczba"] == 1

    teraz, _ = modul.sprawdz_tekst(
        "p.js", "el.innerHTML = x;\nel.innerHTML = x;\nel.innerHTML = y;"
    )
    nowe, nieuzyte = modul.nowe_trafienia(teraz, baseline)
    # Drugie wystąpienie tej samej linii też jest nowe (licznik w baseline).
    assert [t.linia for t in nowe] == [2, 3]
    assert nieuzyte == Counter()


def test_baseline_zglasza_nieuzyte_wpisy(tmp_path):
    stare, _ = modul.sprawdz_tekst("p.js", "el.innerHTML = x;\nel.innerHTML = y;")
    baseline = Counter((t.plik, t.regula, t.odcisk) for t in stare)
    teraz, _ = modul.sprawdz_tekst("p.js", "el.innerHTML = x;")
    nowe, nieuzyte = modul.nowe_trafienia(teraz, baseline)
    assert nowe == []
    assert sum(nieuzyte.values()) == 1


@pytest.mark.parametrize(
    ("plik", "sprawdzany"),
    [
        ("src/bpp/static/bpp/js/zapytanie.js", True),
        ("src/bpp/templates/browse/autor.html", True),
        ("src/bpp/views/browse/rekord.py", True),
        ("src/bpp/tests/test_x.py", False),
        ("src/bpp/migrations/0001_initial.py", False),
        ("src/bpp/static/admin/js/vendor/jquery/jquery.js", False),
        ("src/bpp/static/kbw-keypad/dist/js/x.js", False),
        ("src/x/static/x.min.js", False),
        ("src/bpp/static/500.html", False),
        ("README.md", False),
    ],
)
def test_wybor_plikow(plik, sprawdzany):
    assert modul.czy_sprawdzac(plik) is sprawdzany


def test_cale_repo_zgodne_z_baseline(capsys):
    """Nowe wystąpienie bez wpisu w baseline i bez ``xss-ok`` = czerwony test
    (na wypadek commita z pominięciem pre-commit)."""
    if not (modul.KATALOG_REPO / ".git").exists():
        pytest.skip("brak repozytorium git")
    assert modul.main(["--wszystkie"]) == 0, capsys.readouterr().err
