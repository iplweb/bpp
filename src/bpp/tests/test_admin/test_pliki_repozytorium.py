"""Pliki pracy dołączane do rekordu jako elementy repozytorium
(``bpp.pliki_repozytorium``) — wspólne dla importera i dodawania pracy
ze zgłoszenia w redagowaniu."""

import pytest
from django.core.files.base import ContentFile
from model_bakery import baker

from bpp.const import TRYB_DOSTEPU
from bpp.models import Element_Repozytorium, Wydawnictwo_Ciagle
from bpp.pliki_repozytorium import (
    RODZAJ_PELNY_TEKST,
    dolacz_pliki_do_rekordu,
    pliki_zgloszenia,
)
from zglos_publikacje.models import Zgloszenie_Publikacji_Zalacznik

PDF = b"%PDF-1.4 pelny tekst pracy"


@pytest.fixture
def katalog_media(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    return tmp_path


def _elementy(rekord):
    return list(rekord.elementy_repozytorium.all())


@pytest.mark.django_db
def test_kopia_pliku_niejawna_pelny_tekst(katalog_media):
    zrodlo = katalog_media / "praca.pdf"
    zrodlo.write_bytes(PDF)
    rekord = baker.make(Wydawnictwo_Ciagle)

    wynik = dolacz_pliki_do_rekordu(rekord, [(str(zrodlo), "Praca.pdf")])

    (el,) = _elementy(rekord)
    assert wynik.dolaczone == ["Praca.pdf"]
    assert el.rodzaj == RODZAJ_PELNY_TEKST
    assert el.tryb_dostepu == TRYB_DOSTEPU.NIEJAWNY.value
    assert el.nazwa_pliku == "Praca.pdf"
    assert el.plik.name.startswith("protected/repozytorium/")
    assert el.plik.read() == PDF
    # Kopia, nie przeniesienie.
    assert zrodlo.read_bytes() == PDF


@pytest.mark.django_db
def test_ponowne_dolaczenie_nie_dubluje(katalog_media):
    zrodlo = katalog_media / "praca.pdf"
    zrodlo.write_bytes(PDF)
    rekord = baker.make(Wydawnictwo_Ciagle)

    dolacz_pliki_do_rekordu(rekord, [(str(zrodlo), "a.pdf")])
    el = _elementy(rekord)[0]
    el.delete()  # w koszu też się liczy
    wynik = dolacz_pliki_do_rekordu(rekord, [(str(zrodlo), "b.pdf")])

    assert wynik.juz_byly == ["b.pdf"]
    assert Element_Repozytorium.global_objects.filter(object_id=rekord.pk).count() == 1


@pytest.mark.django_db
def test_brak_pliku_to_komunikat_nie_blad(katalog_media):
    rekord = baker.make(Wydawnictwo_Ciagle)

    wynik = dolacz_pliki_do_rekordu(rekord, [(str(katalog_media / "nie-ma.pdf"), "x.pdf")])

    assert _elementy(rekord) == []
    assert wynik.brakujace == ["x.pdf"]
    assert "„x.pdf”" in wynik.komunikat_o_brakujacych()


@pytest.mark.django_db
def test_admin_dodanie_ze_zgloszenia_kopiuje_plik_i_zalaczniki(
    katalog_media, rf, admin_user, zgloszenie_publikacji
):
    from bpp.admin.zglos_publikacje_helpers import (
        UzupelniajWstepneDanePoNumerzeZgloszeniaMixin,
    )

    z = zgloszenie_publikacji
    z.plik.save("glowny.pdf", ContentFile(PDF), save=False)
    z.oryginalna_nazwa_pliku = "Główny.pdf"
    z.save()
    zal = Zgloszenie_Publikacji_Zalacznik(
        zgloszenie=z, oryginalna_nazwa_pliku="Suplement.pdf"
    )
    zal.plik.save("s.pdf", ContentFile(b"%PDF suplement"), save=True)
    assert len(pliki_zgloszenia(z)) == 2

    class Baza:
        def response_add(self, request, obj, post_url_continue=None):
            return "ok"

    class Admin(UzupelniajWstepneDanePoNumerzeZgloszeniaMixin, Baza):
        pass

    rekord = baker.make(Wydawnictwo_Ciagle, rok=2024)
    request = rf.post(f"/admin/bpp/wydawnictwo_ciagle/add/?numer_zgloszenia={z.pk}")
    request.user = admin_user
    Admin().response_add(request, rekord)
    Admin().response_add(request, rekord)  # drugi raz — bez duplikatów

    assert sorted(e.nazwa_pliku for e in _elementy(rekord)) == [
        "Główny.pdf",
        "Suplement.pdf",
    ]
    z.refresh_from_db()
    assert z.plik  # plik zostaje przy zgłoszeniu
