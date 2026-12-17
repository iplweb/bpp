"""FD#719: „📋 Kopiuj na kolejny rok” dla powiązań autor–dyscyplina."""

from decimal import Decimal

import pytest
from denorm.models import DirtyInstance
from django.contrib.admin.models import ADDITION, LogEntry
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from model_bakery import baker

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.kopiowanie_dyscyplin_autorow import (
    oznacz_prace_do_przeliczenia,
    przygotuj_kopie,
    zastosuj_kopie,
)
from bpp.models import Autor, Autor_Dyscyplina, Wydawnictwo_Ciagle
from ewaluacja_common.models import Rodzaj_Autora

URL = "admin:bpp_autor_dyscyplina_kopiuj_na_kolejny_rok"
URL_LISTY = "admin:bpp_autor_dyscyplina_kopiuj_na_kolejny_rok_lista"


def _dane(**kw):
    """POST formularza kopii; domyślnie wszystkie rodzaje autora."""
    kw.setdefault("rok_zrodlowy", 2026)
    kw.setdefault("rok_docelowy", 2027)
    kw.setdefault(
        "rodzaje_autora", list(Rodzaj_Autora.objects.values_list("pk", flat=True))
    )
    return kw


def _ad(autor, rok, dyscyplina, **kw):
    kw.setdefault("rodzaj_autora", Rodzaj_Autora.objects.get(skrot="N"))
    kw.setdefault("wymiar_etatu", Decimal("1.00"))
    kw.setdefault("procent_dyscypliny", Decimal("100.00"))
    return Autor_Dyscyplina.objects.create(
        autor=autor, rok=rok, dyscyplina_naukowa=dyscyplina, **kw
    )


@pytest.fixture
def trzech_autorow(dyscyplina1, dyscyplina2):
    a1, a2, a3 = (baker.make(Autor, nazwisko=f"Kowalski{n}") for n in range(3))
    _ad(
        a1,
        2026,
        dyscyplina1,
        procent_dyscypliny=Decimal("60.00"),
        subdyscyplina_naukowa=dyscyplina2,
        procent_subdyscypliny=Decimal("40.00"),
        wymiar_etatu=Decimal("0.50"),
    )
    _ad(a2, 2026, dyscyplina1)
    _ad(a3, 2026, dyscyplina2)
    return a1, a2, a3


@pytest.mark.django_db
def test_przygotuj_kopie_nic_nie_zapisuje(trzech_autorow):
    plan = przygotuj_kopie(2026, 2027)
    assert len(plan.do_utworzenia) == 3
    assert not Autor_Dyscyplina.objects.filter(rok=2027).exists()


@pytest.mark.django_db
def test_przygotuj_kopie_ten_sam_rok_blad(trzech_autorow):
    with pytest.raises(ValueError):
        przygotuj_kopie(2026, 2026)


@pytest.mark.django_db
def test_zastosuj_kopie_kopiuje_caly_wiersz_bez_dat_zatrudnienia(
    trzech_autorow, dyscyplina1, dyscyplina2, admin_user
):
    a1 = trzech_autorow[0]
    Autor_Dyscyplina.objects.filter(autor=a1, rok=2026).update(
        zatrudnienie_od="2020-01-01T00:00:00Z"
    )

    wynik = zastosuj_kopie(2026, 2027, user=admin_user)

    assert wynik.utworzono == 3
    nowy = Autor_Dyscyplina.objects.get(autor=a1, rok=2027)
    assert nowy.rodzaj_autora.skrot == "N"
    assert nowy.wymiar_etatu == Decimal("0.50")
    assert nowy.dyscyplina_naukowa == dyscyplina1
    assert nowy.procent_dyscypliny == Decimal("60.00")
    assert nowy.subdyscyplina_naukowa == dyscyplina2
    assert nowy.procent_subdyscypliny == Decimal("40.00")
    assert nowy.zatrudnienie_od is None
    assert nowy.zatrudnienie_do is None
    # Historia: wpis „dodano” na każdy nowy wiersz.
    assert (
        LogEntry.objects.filter(
            content_type=ContentType.objects.get_for_model(Autor_Dyscyplina),
            action_flag=ADDITION,
            object_id__in=[
                str(pk)
                for pk in Autor_Dyscyplina.objects.filter(rok=2027).values_list(
                    "pk", flat=True
                )
            ],
        ).count()
        == 3
    )


@pytest.mark.django_db
def test_zastosuj_kopie_nie_nadpisuje_istniejacych(
    trzech_autorow, dyscyplina1, dyscyplina2, admin_user
):
    a1, a2, a3 = trzech_autorow
    # a2: identyczny wpis w 2027 → pominięty; a3: inna dyscyplina → rozbieżność.
    _ad(a2, 2027, dyscyplina1)
    _ad(a3, 2027, dyscyplina1, procent_dyscypliny=Decimal("50.00"))

    plan = przygotuj_kopie(2026, 2027)
    assert [ad.autor_id for ad in plan.do_utworzenia] == [a1.pk]
    assert [ad.autor_id for ad in plan.identyczne] == [a2.pk]
    assert [r.docelowy.autor_id for r in plan.rozbieznosci] == [a3.pk]

    wynik = zastosuj_kopie(2026, 2027, user=admin_user)
    assert wynik.utworzono == 1
    a3_2027 = Autor_Dyscyplina.objects.get(autor=a3, rok=2027)
    assert a3_2027.dyscyplina_naukowa == dyscyplina1
    assert a3_2027.procent_dyscypliny == Decimal("50.00")


@pytest.mark.django_db
def test_zastosuj_kopie_zawezenie_do_autorow(trzech_autorow, admin_user):
    a1, a2, a3 = trzech_autorow
    wynik = zastosuj_kopie(2026, 2027, autorzy=[a1.pk, a3.pk], user=admin_user)
    assert wynik.utworzono == 2
    assert set(
        Autor_Dyscyplina.objects.filter(rok=2027).values_list("autor_id", flat=True)
    ) == {a1.pk, a3.pk}


def _autorzy_z_tytulem(n, dyscyplina1, dyscyplina2):
    from bpp.models import Tytul

    tytul = baker.make(Tytul)
    for i in range(n):
        _ad(
            baker.make(Autor, nazwisko=f"Nowak{i}", tytul=tytul),
            2026,
            dyscyplina1,
            procent_dyscypliny=Decimal("50.00"),
            subdyscyplina_naukowa=dyscyplina2,
            procent_subdyscypliny=Decimal("50.00"),
        )


@pytest.mark.django_db
def test_przygotuj_kopie_stala_liczba_zapytan(
    trzech_autorow, dyscyplina1, dyscyplina2, django_assert_max_num_queries
):
    _autorzy_z_tytulem(20, dyscyplina1, dyscyplina2)
    with django_assert_max_num_queries(3):
        plan = przygotuj_kopie(2026, 2027)
        [(str(ad), str(ad.autor)) for ad in plan.do_utworzenia]
    assert len(plan.do_utworzenia) == 23


@pytest.mark.django_db
def test_zastosuj_kopie_liczba_zapytan_nie_rosnie(
    dyscyplina1, dyscyplina2, admin_user, django_assert_max_num_queries
):
    """Zapis 5 i 25 wierszy kosztuje tyle samo zapytań (bez N+1)."""
    _autorzy_z_tytulem(5, dyscyplina1, dyscyplina2)
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    with CaptureQueriesContext(connection) as male:
        zastosuj_kopie(2026, 2027, user=admin_user)
    Autor_Dyscyplina.objects.filter(rok=2026).delete()
    Autor_Dyscyplina.objects.filter(rok=2027).delete()
    _autorzy_z_tytulem(25, dyscyplina1, dyscyplina2)
    with django_assert_max_num_queries(len(male.captured_queries)):
        wynik = zastosuj_kopie(2026, 2027, user=admin_user)
    assert wynik.utworzono == 25


@pytest.mark.django_db
def test_zastosuj_kopie_drugi_raz_nic_nie_tworzy(trzech_autorow, admin_user):
    zastosuj_kopie(2026, 2027, user=admin_user)
    wynik = zastosuj_kopie(2026, 2027, user=admin_user)
    assert wynik.utworzono == 0
    assert len(wynik.plan.identyczne) == 3


@pytest.mark.django_db
def test_oznacz_prace_do_przeliczenia(
    wydawnictwo_ciagle, autor_jan_kowalski, jednostka, dyscyplina1, admin_user
):
    """Po kopii prace roku docelowego autora z dyscypliną trafiają do kolejki
    przeliczeń denorm (sloty zależą od rodzaju autora w roku pracy)."""
    _ad(autor_jan_kowalski, 2026, dyscyplina1)
    wydawnictwo_ciagle.rok = 2027
    wydawnictwo_ciagle.save()
    wca = wydawnictwo_ciagle.dodaj_autora(autor_jan_kowalski, jednostka)
    # Dyscyplina w pracy wpisana „na zapas” (np. przed usunięciem/importem):
    # bezpośrednio w bazie, z pominięciem walidacji.
    type(wca).objects.filter(pk=wca.pk).update(dyscyplina_naukowa=dyscyplina1)
    ct = ContentType.objects.get_for_model(Wydawnictwo_Ciagle)
    DirtyInstance.objects.all().delete()

    wynik = zastosuj_kopie(2026, 2027, user=admin_user)

    assert wynik.prac_do_przeliczenia == 1
    assert DirtyInstance.objects.filter(
        content_type=ct,
        object_id=wydawnictwo_ciagle.pk,
        func_name="cached_punkty_dyscyplin",
    ).exists()


@pytest.mark.django_db
def test_oznacz_prace_do_przeliczenia_pusta_lista():
    assert oznacz_prace_do_przeliczenia(2027, []) == 0


# --- widok w adminie ---


@pytest.fixture
def redaktor(django_user_model):
    u = django_user_model.objects.create_user(
        username="redaktor719", password="hal" + "o719"
    )
    u.is_staff = True
    u.save()
    u.user_permissions.add(
        *Permission.objects.filter(
            content_type__app_label="bpp", content_type__model="autor_dyscyplina"
        )
    )
    u.groups.add(Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)[0])
    return u


@pytest.fixture
def redaktor_client(client, redaktor):
    client.force_login(redaktor)
    return client


@pytest.mark.django_db
def test_widok_get_formularza(redaktor_client):
    res = redaktor_client.get(reverse(URL))
    assert res.status_code == 200
    tresc = res.content.decode()
    assert "Rok źródłowy" in tresc
    assert "Pokaż podgląd" in tresc


@pytest.mark.django_db
def test_przycisk_na_liscie(redaktor_client):
    res = redaktor_client.get(reverse("admin:bpp_autor_dyscyplina_changelist"))
    assert res.status_code == 200
    tresc = res.content.decode()
    assert "📋 Kopiuj na kolejny rok" in tresc
    assert reverse(URL) in tresc


@pytest.mark.django_db
def test_widok_podglad_nie_zapisuje(redaktor_client, trzech_autorow):
    res = redaktor_client.post(
        reverse(URL), _dane(podglad="1")
    )
    assert res.status_code == 200
    assert "Zostanie utworzonych:</strong> 3" in res.content.decode()
    assert not Autor_Dyscyplina.objects.filter(rok=2027).exists()


@pytest.mark.django_db
def test_widok_ten_sam_rok_blad_walidacji(redaktor_client, trzech_autorow):
    res = redaktor_client.post(
        reverse(URL), _dane(rok_docelowy=2026, podglad="1")
    )
    assert res.status_code == 200
    assert "Rok docelowy musi być różny" in res.content.decode()


@pytest.mark.django_db
def test_widok_zastosuj(redaktor_client, trzech_autorow, dyscyplina1):
    a1, a2, a3 = trzech_autorow
    _ad(a3, 2027, dyscyplina1)  # rozbieżność
    res = redaktor_client.post(
        reverse(URL),
        _dane(zastosuj="1"),
        follow=True,
    )
    assert res.status_code == 200
    assert Autor_Dyscyplina.objects.filter(rok=2027).count() == 3
    assert Autor_Dyscyplina.objects.get(autor=a3, rok=2027).dyscyplina_naukowa == (
        dyscyplina1
    )
    tresc = res.content.decode()
    assert "utworzono 2" in tresc
    assert "pominięto 1 rozbieżnych" in tresc


@pytest.mark.django_db
def test_akcja_kopiuj_zaznaczone(redaktor_client, trzech_autorow):
    a1, a2, a3 = trzech_autorow
    zaznaczone = Autor_Dyscyplina.objects.filter(autor__in=[a1, a2])
    res = redaktor_client.post(
        reverse("admin:bpp_autor_dyscyplina_changelist"),
        {
            "action": "kopiuj_zaznaczone_na_kolejny_rok",
            "_selected_action": [ad.pk for ad in zaznaczone],
        },
    )
    assert res.status_code == 200
    form = res.context["form"]
    assert form.initial["rok_zrodlowy"] == 2026
    assert form.initial["rok_docelowy"] == 2027
    autorzy = form.initial["autorzy"]
    assert autorzy == ",".join(str(x) for x in sorted([a1.pk, a2.pk]))

    res = redaktor_client.post(
        reverse(URL),
        _dane(autorzy=autorzy, zastosuj="1"),
    )
    assert res.status_code == 302
    assert set(
        Autor_Dyscyplina.objects.filter(rok=2027).values_list("autor_id", flat=True)
    ) == {a1.pk, a2.pk}


@pytest.mark.django_db
def test_widok_nieprawidlowa_lista_autorow(redaktor_client, trzech_autorow):
    res = redaktor_client.post(
        reverse(URL),
        _dane(autorzy="1,²", podglad=1),
    )
    assert res.status_code == 200
    assert "Nieprawidłowa lista autorów" in res.content.decode()


@pytest.mark.django_db
def test_bez_grupy_brak_dostepu(client, django_user_model, trzech_autorow):
    u = django_user_model.objects.create_user(
        username="obcy719", password="hal" + "o719"
    )
    u.is_staff = True
    u.save()
    u.user_permissions.add(
        *Permission.objects.filter(
            content_type__app_label="bpp", content_type__model="autor_dyscyplina"
        )
    )
    client.force_login(u)
    assert client.get(reverse(URL)).status_code == 403
    res = client.post(
reverse(URL), _dane(zastosuj="1"))
    assert res.status_code == 403
    assert not Autor_Dyscyplina.objects.filter(rok=2027).exists()


@pytest.mark.django_db
def test_niezalogowany_przekierowanie(client):
    res = client.get(reverse(URL))
    assert res.status_code == 302


# --- FD#719, druga runda: rodzaje autora, pełna lista, odznaczanie osób ---


def _rodzaj(skrot):
    return Rodzaj_Autora.objects.get(skrot=skrot)


@pytest.fixture
def pracownik_i_doktorant(dyscyplina1):
    pracownik = baker.make(Autor, nazwisko="Pracownik")
    doktorant = baker.make(Autor, nazwisko="Doktorant")
    bez_rodzaju = baker.make(Autor, nazwisko="Bezrodzaju")
    _ad(pracownik, 2026, dyscyplina1, rodzaj_autora=_rodzaj("N"))
    _ad(doktorant, 2026, dyscyplina1, rodzaj_autora=_rodzaj("D"))
    _ad(bez_rodzaju, 2026, dyscyplina1, rodzaj_autora=None)
    return pracownik, doktorant, bez_rodzaju


def _skopiowani():
    return set(
        Autor_Dyscyplina.objects.filter(rok=2027).values_list("autor_id", flat=True)
    )


@pytest.mark.django_db
def test_przygotuj_kopie_tylko_wybrane_rodzaje(pracownik_i_doktorant):
    pracownik, _doktorant, _bez = pracownik_i_doktorant
    plan = przygotuj_kopie(2026, 2027, rodzaje_autora=[_rodzaj("N").pk])
    assert [ad.autor_id for ad in plan.do_utworzenia] == [pracownik.pk]


@pytest.mark.django_db
def test_widok_formularz_ma_rodzaje_autora_zaznaczone(redaktor_client):
    res = redaktor_client.get(reverse(URL))
    form = res.context["form"]
    assert set(form.initial["rodzaje_autora"]) == set(
        Rodzaj_Autora.objects.values_list("pk", flat=True)
    )
    assert "Rodzaje autora do skopiowania" in res.content.decode()


@pytest.mark.django_db
def test_widok_zastosuj_tylko_rodzaj_n(redaktor_client, pracownik_i_doktorant):
    """Klientka: kopiować tylko N, bez doktorantów (D)."""
    pracownik, _doktorant, _bez = pracownik_i_doktorant
    res = redaktor_client.post(
        reverse(URL), _dane(rodzaje_autora=[_rodzaj("N").pk], zastosuj="1")
    )
    assert res.status_code == 302
    assert _skopiowani() == {pracownik.pk}


@pytest.mark.django_db
def test_widok_wszystkie_rodzaje_kopiuja_tez_bez_rodzaju(
    redaktor_client, pracownik_i_doktorant
):
    res = redaktor_client.post(reverse(URL), _dane(zastosuj="1"))
    assert res.status_code == 302
    assert _skopiowani() == {a.pk for a in pracownik_i_doktorant}


@pytest.mark.django_db
def test_widok_bez_rodzaju_blad_walidacji(redaktor_client, pracownik_i_doktorant):
    res = redaktor_client.post(
        reverse(URL), _dane(rodzaje_autora=[], zastosuj="1")
    )
    assert res.status_code == 200
    assert "Wybierz co najmniej jeden rodzaj autora" in res.content.decode()
    assert not _skopiowani()


@pytest.mark.django_db
def test_widok_podglad_rodzaje_w_ukrytych_polach(
    redaktor_client, pracownik_i_doktorant
):
    n = _rodzaj("N")
    res = redaktor_client.post(
        reverse(URL), _dane(rodzaje_autora=[n.pk], podglad="1")
    )
    tresc = res.content.decode()
    assert "Zostanie utworzonych:</strong> 1" in tresc
    assert "Rodzaje autora: N." in tresc
    assert f'name="rodzaje_autora" value="{n.pk}"' in tresc
    assert 'class="kopia-wybor"' in tresc


@pytest.mark.django_db
def test_widok_zastosuj_bez_odznaczonych(redaktor_client, trzech_autorow):
    a1, a2, a3 = trzech_autorow
    res = redaktor_client.post(
        reverse(URL), _dane(wykluczeni=f"{a1.pk},{a3.pk}", zastosuj="1"), follow=True
    )
    assert _skopiowani() == {a2.pk}
    assert "pominięto 2 odznaczonych w podglądzie" in res.content.decode()


@pytest.mark.django_db
def test_widok_podglad_ignoruje_odznaczonych(redaktor_client, trzech_autorow):
    a1, _a2, _a3 = trzech_autorow
    res = redaktor_client.post(reverse(URL), _dane(wykluczeni=str(a1.pk), podglad=1))
    assert "Zostanie utworzonych:</strong> 3" in res.content.decode()


@pytest.mark.django_db
def test_widok_pelna_lista_doczytywana(redaktor_client, trzech_autorow, monkeypatch):
    """Lista „Zostaną utworzone” nie jest już ucinana: pierwsza porcja
    w podglądzie, reszta doczytywana htmx-em po przewinięciu."""
    from bpp.admin import autor_dyscyplina

    monkeypatch.setattr(autor_dyscyplina, "MAKS_WIERSZY_PODGLADU", 2)
    a1, a2, a3 = trzech_autorow

    res = redaktor_client.post(reverse(URL), _dane(podglad="1"))
    tresc = res.content.decode()
    assert "Wczytuję kolejne osoby… (jeszcze 1)" in tresc
    assert reverse(URL_LISTY) in tresc
    assert f'value="{a3.pk}"' not in tresc

    res = redaktor_client.post(
        reverse(URL_LISTY), _dane(od="2", wykluczeni=str(a3.pk))
    )
    assert res.status_code == 200
    tresc = res.content.decode()
    assert f'class="kopia-wybor" value="{a3.pk}"' in tresc
    # odznaczony zostaje na liście, ale bez zaznaczenia
    assert f'value="{a3.pk}" aria-label="Kopiuj: {a3}" />' in tresc
    assert "Wczytuję kolejne" not in tresc
    assert not _skopiowani()


@pytest.mark.django_db
def test_lista_tylko_post_i_uprawnienia(redaktor_client, trzech_autorow):
    from django.test import Client

    assert redaktor_client.get(reverse(URL_LISTY)).status_code == 405
    assert (
        redaktor_client.post(reverse(URL_LISTY), _dane(od="x")).status_code == 400
    )
    # niezalogowany → logowanie
    assert Client().post(reverse(URL_LISTY), _dane(od="0")).status_code == 302
