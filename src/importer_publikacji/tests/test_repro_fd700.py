"""FD#700: tworzenie rekordu w importerze jest atomowe.

Na produkcji (IHiT, 7.12.2026) dopisywanie autorów do świeżo utworzonego
rekordu kończyło się ``deadlock detected`` (worker kolejki denorm przeliczał
rekord równolegle z importerem). Zapisy importera nie były objęte jedną
transakcją, więc po błędzie zostawał rekord z częścią autorów, sesja
dostawała status „import nieudany”, a „Spróbuj ponownie” tworzył kolejny duplikat.

Teraz błąd w dowolnym momencie tworzenia (tu: przy drugim autorze) wycofuje
wszystko — nie zostaje ani rekord, ani autorstwa — a ponowienie tworzy
dokładnie jeden kompletny rekord.
"""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest
from denorm.models import DirtyInstance
from django.contrib.contenttypes.models import ContentType
from django.db import OperationalError, connection
from model_bakery import baker

from bpp.models import (
    Autor,
    Autor_Jednostka,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Ciagle_Autor,
)
from importer_publikacji.models import ImportedAuthor, ImportSession
from importer_publikacji.tasks import create_publication_task
from importer_publikacji.tests.test_views_create_publication import (
    _make_session_for_publication,
)
from importer_publikacji.views import _create_publication

TYTUL = "Spectroscopic Sensing for Hydroponic Crop Monitoring"


@pytest.fixture
def sesja_z_dwoma_autorami(
    importer_user,
    jezyki,
    charaktery_formalne,
    typy_kbn,
    statusy_korekt,
    typy_odpowiedzialnosci,
    uczelnia,
    jednostka,
):
    sesja = _make_session_for_publication(
        importer_user,
        jezyki,
        charaktery_formalne,
        typy_kbn,
        statusy_korekt,
        typy_odpowiedzialnosci,
    )
    sesja.normalized_data["title"] = TYTUL
    sesja.uczelnia = uczelnia
    sesja.status = ImportSession.Status.CREATING
    sesja.save()
    for order, (nazwisko, imiona) in enumerate(
        [("Mrówka", "Piotr"), ("Maszczyk", "Piotr")]
    ):
        autor = baker.make(Autor, nazwisko=nazwisko, imiona=imiona)
        Autor_Jednostka.objects.create(autor=autor, jednostka=jednostka)
        baker.make(
            ImportedAuthor,
            session=sesja,
            order=order,
            family_name=nazwisko,
            given_name=imiona,
            match_status=ImportedAuthor.MatchStatus.MANUAL,
            matched_autor=autor,
            matched_jednostka=jednostka,
            zapisany_jako=f"{nazwisko} {imiona}",
        )
    return sesja


def _deadlock_przy_drugim_autorze():
    """``patch`` na ``dodaj_autora``: pierwszy autor zapisuje się naprawdę,
    drugi kończy się błędem bazy jak na produkcji."""
    oryginal = Wydawnictwo_Ciagle.dodaj_autora
    wywolania = []

    def dodaj_autora(self, *args, **kwargs):
        wywolania.append(1)
        if len(wywolania) == 2:
            raise OperationalError("deadlock detected")
        return oryginal(self, *args, **kwargs)

    return patch.object(Wydawnictwo_Ciagle, "dodaj_autora", dodaj_autora)


@pytest.mark.django_db
def test_blad_przy_dodawaniu_autora_nie_zostawia_rekordu(sesja_z_dwoma_autorami):
    with _deadlock_przy_drugim_autorze():
        with pytest.raises(OperationalError):
            _create_publication(sesja_z_dwoma_autorami)

    assert not Wydawnictwo_Ciagle.objects.filter(tytul_oryginalny=TYTUL).exists()
    assert not Wydawnictwo_Ciagle_Autor.objects.filter(
        rekord__tytul_oryginalny=TYTUL
    ).exists()


@pytest.mark.django_db
def test_ponowienie_po_bledzie_tworzy_jeden_kompletny_rekord(
    sesja_z_dwoma_autorami,
):
    sesja = sesja_z_dwoma_autorami
    argumenty = [sesja.pk, sesja.created_by_id, False]

    with _deadlock_przy_drugim_autorze():
        with pytest.raises(OperationalError):
            create_publication_task.apply(args=argumenty).get()

    sesja.refresh_from_db()
    assert sesja.status == ImportSession.Status.IMPORT_FAILED
    assert sesja.created_record_id is None
    assert not Wydawnictwo_Ciagle.objects.filter(tytul_oryginalny=TYTUL).exists()

    # „Spróbuj ponownie” — tym razem bez błędu.
    create_publication_task.apply(args=argumenty).get()

    sesja.refresh_from_db()
    assert sesja.status == ImportSession.Status.COMPLETED
    rekord = Wydawnictwo_Ciagle.objects.get(tytul_oryginalny=TYTUL)
    assert sesja.created_record_id == rekord.pk
    assert list(
        rekord.autorzy_set.order_by("kolejnosc").values_list("zapisany_jako", flat=True)
    ) == ["Mrówka Piotr", "Maszczyk Piotr"]


@pytest.mark.django_db(transaction=True)
def test_kolejka_denorm_nie_widzi_rekordu_w_trakcie_importu(sesja_z_dwoma_autorami):
    """Sedno FD#700: worker ``denorm-queue`` (osobne połączenie z bazą) nie
    może dobrać się do rekordu, zanim importer skończy dopisywać autorów.

    Na produkcji worker widział świeży rekord i wpisy ``denorm_dirtyinstance``
    od razu po pierwszym ``INSERT`` (brak transakcji), zaczynał przeliczać
    opis rekordu i blokował się z importerem dopisującym kolejnego autora.
    Tu w środku importu — po zapisaniu pierwszego autora — zaglądamy do bazy
    z osobnego wątku (= osobne połączenie, jak worker) i sprawdzamy, że nie
    widać ani rekordu, ani jego wpisów do przeliczenia.
    """
    ct = ContentType.objects.get_for_model(Wydawnictwo_Ciagle)
    brudne_przed = set(
        DirtyInstance.objects.filter(content_type=ct).values_list(
            "object_id", flat=True
        )
    )
    oryginal = Wydawnictwo_Ciagle.dodaj_autora
    obserwacje = []

    def widok_workera():
        try:
            return (
                Wydawnictwo_Ciagle.objects.filter(tytul_oryginalny=TYTUL).exists(),
                set(
                    DirtyInstance.objects.filter(content_type=ct).values_list(
                        "object_id", flat=True
                    )
                )
                - brudne_przed,
            )
        finally:
            connection.close()

    def dodaj_autora(self, *args, **kwargs):
        wynik = oryginal(self, *args, **kwargs)
        if not obserwacje:
            with ThreadPoolExecutor(1) as pula:
                obserwacje.append(pula.submit(widok_workera).result(timeout=30))
        return wynik

    with patch.object(Wydawnictwo_Ciagle, "dodaj_autora", dodaj_autora):
        rekord = _create_publication(sesja_z_dwoma_autorami)

    assert obserwacje == [(False, set())], (
        "w trakcie importu inne połączenie widzi rekord albo jego wpisy "
        "denorm — worker kolejki może go przeliczać równolegle (deadlock)"
    )
    # Po zakończeniu importu worker widzi już kompletny rekord.
    rekord = Wydawnictwo_Ciagle.objects.get(pk=rekord.pk)
    assert rekord.autorzy_set.count() == 2
