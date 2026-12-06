"""FD#671 — dymek z afiliacją i dyscypliną autora na stronie rekordu.

Po najechaniu myszą (albo fokusie / stuknięciu) na nazwisko autora na liście
autorów strony pracy ma się pokazać: pełne imię i nazwisko z tytułem
naukowym, afiliacja autora W TEJ PRACY (jednostka i uczelnia z przypisania
autor–rekord), dyscyplina, jeśli przypisana, oraz ORCID, jeśli jest.
"""

import re
from types import SimpleNamespace

import pytest
from django.contrib.contenttypes.models import ContentType
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor, Autor_Dyscyplina, Tytul, Wydawnictwo_Ciagle_Autor
from bpp.templatetags.prace import autor_nazwa


def _przypisz_dyscypline(autor, dyscyplina, rok):
    Autor_Dyscyplina.objects.create(
        autor=autor, rok=rok, dyscyplina_naukowa=dyscyplina
    )


def _url(wydawnictwo_ciagle):
    return reverse(
        "bpp:browse_praca",
        args=(
            ContentType.objects.get(app_label="bpp", model="wydawnictwo_ciagle").pk,
            wydawnictwo_ciagle.pk,
        ),
    )


def _lista_autorow(html):
    """Fragment strony z listą autorów (bez opisu bibliograficznego itd.)."""
    poczatek = html.index('class="praca-mono__authors-section')
    return html[poczatek : html.index("<!-- Main content", poczatek)]


@pytest.mark.django_db
def test_dymek_afiliacja_i_dyscyplina_na_stronie_rekordu(
    client,
    wydawnictwo_ciagle,
    autor_jan_kowalski,
    jednostka,
    dyscyplina1,
    typ_odpowiedzialnosci_autor,
    denorms,
):
    autor_jan_kowalski.orcid = "0000-0002-1825-0097"
    autor_jan_kowalski.save()
    _przypisz_dyscypline(autor_jan_kowalski, dyscyplina1, wydawnictwo_ciagle.rok)
    # Na liście autor zapisany z inicjałem — dymek pokazuje pełne dane.
    wa = wydawnictwo_ciagle.dodaj_autora(
        autor_jan_kowalski,
        jednostka,
        zapisany_jako="Kowalski J.",
        dyscyplina_naukowa=dyscyplina1,
    )
    denorms.flush()

    res = client.get(_url(wydawnictwo_ciagle), follow=True)
    assert res.status_code == 200
    lista = _lista_autorow(res.content.decode("utf-8"))

    dymek_id = f"afiliacja-p-{wa.pk}"
    # Nazwisko (tu: link do strony autora) wskazuje dymek jako swój opis —
    # czytnik ekranu odczyta afiliację przy fokusie na nazwisku.
    assert f'aria-describedby="{dymek_id}"' in lista
    dymek = re.search(
        rf'<span class="author-tip__dymek" role="tooltip" id="{dymek_id}">'
        r"(.*?)</span></span>",
        lista,
    )
    assert dymek is not None
    linie = re.findall(r"<span class=\"author-tip__linia\">(.*?)</span>", dymek.group(0))
    assert linie == [
        "prof. dr hab. med. Jan Kowalski",
        f"Afiliacja: {jednostka.nazwa}, {jednostka.uczelnia.nazwa}",
        f"Dyscyplina: {dyscyplina1.nazwa}",
        "ORCID: 0000-0002-1825-0097",
    ]
    tresc = dymek.group(1)
    assert jednostka.nazwa in tresc
    assert jednostka.uczelnia.nazwa in tresc
    assert "Afiliacja:" in tresc
    assert f"Dyscyplina: {dyscyplina1.nazwa}" in tresc


@pytest.mark.django_db
def test_dymek_bez_afiliacji_i_obca_jednostka(
    client,
    wydawnictwo_ciagle,
    autor_jan_kowalski,
    autor_jan_nowak,
    jednostka,
    obca_jednostka,
    typ_odpowiedzialnosci_autor,
    denorms,
):
    wydawnictwo_ciagle.dodaj_autora(autor_jan_kowalski, jednostka, afiliuje=False)
    wydawnictwo_ciagle.dodaj_autora(autor_jan_nowak, obca_jednostka, afiliuje=False)
    denorms.flush()

    res = client.get(_url(wydawnictwo_ciagle), follow=True)
    lista = _lista_autorow(res.content.decode("utf-8"))

    assert f"Jednostka: {jednostka.nazwa}, {jednostka.uczelnia.nazwa}" in lista
    assert "(bez afiliacji)" in lista
    # Obca jednostka: sama nazwa, bez przypisywania jej do uczelni.
    assert f"Jednostka: {obca_jednostka.nazwa}</span>" in lista
    # Bez przypisanej dyscypliny i bez ORCID nie ma tych linii.
    assert "Dyscyplina:" not in lista
    assert "ORCID:" not in lista
    assert "dr Jan Nowak</span>" in lista


def _dodaj_autorow(rekord, jednostka, dyscyplina, ile):
    tytul = Tytul.objects.get_or_create(skrot="dr hab.", defaults={"nazwa": "dr hab."})[0]
    for i in range(ile):
        autor = baker.make(
            Autor,
            nazwisko=f"Nazwisko{i:03d}",
            imiona="Imię",
            tytul=tytul,
            orcid=f"0000-0002-{rekord.pk % 10000:04d}-{i:04d}",
        )
        _przypisz_dyscypline(autor, dyscyplina, rekord.rok)
        rekord.dodaj_autora(
            autor,
            jednostka,
            zapisany_jako=f"Nazwisko{i:03d} Imię",
            kolejnosc=i,
            dyscyplina_naukowa=dyscyplina,
        )


@pytest.mark.django_db
def test_dymek_bez_zapytan_per_autor(
    client,
    wydawnictwo_ciagle,
    jednostka,
    dyscyplina1,
    typ_odpowiedzialnosci_autor,
    denorms,
    django_assert_max_num_queries,
):
    from fixtures.conftest_publications import _wydawnictwo_ciagle_maker

    # Dwa rekordy (osobne adresy — strona publiczna bywa cache'owana):
    # 2 autorów i 25 autorów. Liczba zapytań nie może rosnąć z liczbą autorów.
    maly = wydawnictwo_ciagle
    duzy = _wydawnictwo_ciagle_maker(tytul_oryginalny="Duży rekord")
    _dodaj_autorow(maly, jednostka, dyscyplina1, 2)
    _dodaj_autorow(duzy, jednostka, dyscyplina1, 25)
    denorms.flush()

    # Rozgrzewka (cache słowników, sesja itp.), żeby porównywać to samo.
    client.get(_url(maly), follow=True)

    with CaptureQueriesContext(connection) as zapytania_maly:
        assert client.get(_url(maly), follow=True).status_code == 200

    with django_assert_max_num_queries(len(zapytania_maly)):
        res = client.get(_url(duzy), follow=True)
    assert res.status_code == 200
    assert res.content.decode("utf-8").count('role="tooltip"') >= 25


def test_autor_nazwa_bez_danych_afiliacji_bez_dymka():
    # Brak jednostki i dyscypliny (np. dane spoza strony rekordu) — samo
    # nazwisko, jak dotąd: bez dymka i bez tabindex.
    autor = SimpleNamespace(zapisany_jako="Kowalski Jan", autor=None)
    html = str(autor_nazwa(autor))

    assert "tooltip" not in html
    assert "tabindex" not in html


@pytest.mark.django_db
def test_autor_nazwa_bez_linku_fokusowalne(jednostka, dyscyplina1):
    # Autor bez strony (brak linku): nazwisko dostaje tabindex=0, żeby dymek
    # dało się otworzyć z klawiatury.
    wpis = Wydawnictwo_Ciagle_Autor(
        pk=123,
        zapisany_jako="Kowalski Jan",
        jednostka=jednostka,
        dyscyplina_naukowa=dyscyplina1,
        przypieta=False,
    )
    html = str(autor_nazwa(wpis, prefiks="s"))

    assert 'tabindex="0" aria-describedby="afiliacja-s-123"' in html
    assert 'id="afiliacja-s-123"' in html
    assert "(odpięta)" in html
    assert html == html.strip()
    assert "\n" not in html
