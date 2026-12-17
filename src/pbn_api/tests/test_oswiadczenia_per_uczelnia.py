"""Praca współautorska kilku uczelni: każda uczelnia wysyła do PBN
oświadczenia (dyscypliny) WYŁĄCZNIE swoich autorów — oświadczenia autorów
innej uczelni PBN odrzuca. Pozostali autorzy idą jako autorzy, bez dyscyplin.
"""

import pytest
from model_bakery import baker

from bpp.models import Jednostka, Uczelnia
from pbn_api.adapters.wydawnictwo import WydawnictwoPBNAdapter
from pbn_api.exceptions import AutorBezIdentyfikatoraPBN


@pytest.fixture
def druga_uczelnia(uczelnia):
    return baker.make(Uczelnia, skrot="U2", nazwa="Druga uczelnia")


@pytest.fixture
def praca_dwoch_uczelni(zwarte_z_dyscyplinami, druga_uczelnia):
    """Kowalski przechodzi do jednostki drugiej uczelni; Nowak zostaje."""
    jednostka_b = baker.make(
        Jednostka, uczelnia=druga_uczelnia, skupia_pracownikow=True, nazwa="JB"
    )
    kowalski = zwarte_z_dyscyplinami.autorzy_set.get(autor__nazwisko="Kowalski")
    kowalski.jednostka = jednostka_b
    kowalski.save()
    return zwarte_z_dyscyplinami


def _osoby(statements):
    return {s["personObjectId"] for s in statements}


def _pbn_uid(praca, nazwisko):
    return praca.autorzy_set.get(autor__nazwisko=nazwisko).autor.pbn_uid_id


@pytest.mark.django_db
def test_kazda_uczelnia_wysyla_oswiadczenia_swoich_autorow(
    praca_dwoch_uczelni, uczelnia, druga_uczelnia
):
    praca = praca_dwoch_uczelni
    a = WydawnictwoPBNAdapter(praca, uczelnia=uczelnia).pbn_get_json_statements()
    b = WydawnictwoPBNAdapter(praca, uczelnia=druga_uczelnia).pbn_get_json_statements()

    assert _osoby(a) == {_pbn_uid(praca, "Nowak")}
    assert _osoby(b) == {_pbn_uid(praca, "Kowalski")}


@pytest.mark.django_db
def test_bez_uczelni_wszystkie_oswiadczenia(praca_dwoch_uczelni):
    assert (
        len(WydawnictwoPBNAdapter(praca_dwoch_uczelni).pbn_get_json_statements()) == 2
    )


@pytest.mark.django_db
def test_jedna_uczelnia_w_systemie_bez_zmian(zwarte_z_dyscyplinami, uczelnia):
    stmts = WydawnictwoPBNAdapter(
        zwarte_z_dyscyplinami, uczelnia=uczelnia
    ).pbn_get_json_statements()
    assert len(stmts) == 2


@pytest.mark.django_db
def test_wspolautorzy_innej_uczelni_zostaja_autorami(praca_dwoch_uczelni, uczelnia):
    js = {}
    WydawnictwoPBNAdapter(
        praca_dwoch_uczelni, uczelnia=uczelnia
    )._build_authors_and_statements(js)

    nazwiska = {a["lastName"] for a in js["authors"]}
    assert nazwiska == {"Nowak", "Kowalski"}
    assert _osoby(js["statements"]) == {_pbn_uid(praca_dwoch_uczelni, "Nowak")}


@pytest.mark.django_db
def test_afiliacja_na_uczelnie_tylko_dla_wlasnych_autorow(
    praca_dwoch_uczelni, uczelnia
):
    js = {}
    WydawnictwoPBNAdapter(
        praca_dwoch_uczelni, uczelnia=uczelnia, always_affiliate_to_uid="UID-A"
    )._build_authors_and_statements(js)

    po_nazwisku = {a["lastName"]: a for a in js["authors"]}
    assert po_nazwisku["Nowak"]["affiliations"] == ["UID-A"]
    assert po_nazwisku["Kowalski"].get("affiliations") != ["UID-A"]


@pytest.mark.django_db
def test_autor_innej_uczelni_bez_identyfikatora_nie_blokuje(
    praca_dwoch_uczelni, uczelnia, druga_uczelnia
):
    """FD 509: blokada dotyczy tylko autorów uczelni wysyłającej."""
    kowalski = praca_dwoch_uczelni.autorzy_set.get(autor__nazwisko="Kowalski").autor
    kowalski.pbn_uid = None
    kowalski.orcid = None
    kowalski.save()

    WydawnictwoPBNAdapter(
        praca_dwoch_uczelni, uczelnia=uczelnia
    ).sprawdz_identyfikatory_autorow()

    with pytest.raises(AutorBezIdentyfikatoraPBN):
        WydawnictwoPBNAdapter(
            praca_dwoch_uczelni, uczelnia=druga_uczelnia
        ).sprawdz_identyfikatory_autorow()


def _waliduj_artykul_bez_oswiadczen(praca, uczelnia):
    adapter = WydawnictwoPBNAdapter(praca, uczelnia=uczelnia)
    adapter.export_pk_zero = True  # nie testujemy tu reguły PK = 0
    adapter._validate_export({"type": WydawnictwoPBNAdapter.ARTICLE})


@pytest.mark.django_db
def test_tylko_obce_dyscypliny_praca_idzie_do_repozytorium(
    praca_dwoch_uczelni, uczelnia
):
    """Własni autorzy bez przypiętych dyscyplin, obcy z — praca idzie na
    profil tej uczelni bez oświadczeń (samo repozytorium), nie ma błędu."""
    praca_dwoch_uczelni.autorzy_set.filter(autor__nazwisko="Nowak").update(
        przypieta=False
    )

    _waliduj_artykul_bez_oswiadczen(praca_dwoch_uczelni, uczelnia)


@pytest.mark.django_db
def test_bez_zadnych_dyscyplin_nadal_brak_oswiadczen(praca_dwoch_uczelni, uczelnia):
    from pbn_api.exceptions import StatementsMissing

    praca_dwoch_uczelni.autorzy_set.update(przypieta=False)

    with pytest.raises(StatementsMissing):
        _waliduj_artykul_bez_oswiadczen(praca_dwoch_uczelni, uczelnia)


@pytest.mark.django_db
def test_jedna_uczelnia_bez_oswiadczen_nadal_blad(zwarte_z_dyscyplinami, uczelnia):
    from pbn_api.exceptions import StatementsMissing

    zwarte_z_dyscyplinami.autorzy_set.update(przypieta=False)

    with pytest.raises(StatementsMissing):
        _waliduj_artykul_bez_oswiadczen(zwarte_z_dyscyplinami, uczelnia)
