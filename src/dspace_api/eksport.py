import logging
import traceback

from dspace_api.adapters import adapter_for
from dspace_api.client import DSpaceClient
from dspace_api.konflikty import opis_konfliktu, pola_zarzadzane, roznice
from dspace_api.links import public_url_for_sent, url_rekordu, uzywa_handle
from dspace_api.models import Mapowanie_DSpace, SentToDSpace
from dspace_api.pola import mapowanie_pol_dla
from dspace_api.reguly import (
    kolekcje_aktualne,
    kolekcje_z_regul,
    synchronizuj_kolekcje,
)
from dspace_api.selectors import jawne_pliki_rekordu, uczelnie_rekordu

logger = logging.getLogger(__name__)


def eksportuj_rekord(rec):
    """Wachlarz: wyślij rekord do DSpace każdej afiliowanej, skonfigurowanej
    uczelni. Zwraca listę wyników per uczelnia (do raportu w UI/logu)."""
    wyniki = []
    for uczelnia in uczelnie_rekordu(rec):
        wyniki.append(_eksportuj_do_uczelni(rec, uczelnia))
    return wyniki


def _wynik(uczelnia, status, powod="", kolekcje=(), url="", sent_id=None):
    """``kolekcje`` — UUID (str) kolekcji, w których rekord jest po wysyłce:
    najpierw właścicielska (z mapowania charakteru), potem z reguł;
    ``url`` — publiczny adres itemu w DSpace (link w komunikacie po wysyłce);
    ``sent_id`` — PK ``SentToDSpace`` (przy konflikcie: link do podglądu
    różnic w adminie).

    Statusy: ``wyslano``, ``zaktualizowano``, ``bez_zmian``, ``pominieto``,
    ``blad``, ``konflikt`` (w DSpace zmieniono pola zarządzane przez BPP —
    nie wysłano) i ``wstrzymano`` (praca o statusie korekty ukrytym na
    stronach BPP — nie wysłano)."""
    return {
        "uczelnia": uczelnia,
        "status": status,
        "powod": powod,
        "kolekcje": list(kolekcje),
        "url": url or "",
        "sent_id": sent_id,
    }


def nadpisz_konflikt(sent):
    """Wyślij rekord mimo zmian w DSpace (nadpisz) — wyłącznie po jawnym
    potwierdzeniu w adminie. Eksporty automatyczne i masowe nigdy tego nie
    robią."""
    rec = sent.object
    if rec is None:
        return _wynik(sent.uczelnia, "pominieto", "rekord BPP już nie istnieje")
    return _eksportuj_do_uczelni(rec, sent.uczelnia, nadpisz=True)


def _ukryty_status(rec, uczelnia):
    """Status korekty rekordu, gdy jest ukryty na stronach BPP uczelni
    (kanał „podgląd” — strona pracy daje wtedy 403); inaczej ``None``."""
    status_id = getattr(rec, "status_korekty_id", None)
    if status_id is None:
        return None
    if status_id in set(uczelnia.ukryte_statusy("podglad")):
        return rec.status_korekty
    return None


def _wstrzymaj_ukryta(rec, uczelnia, status):
    """Praca ukryta na stronach BPP nie może trafić do publicznego DSpace —
    ani jako nowa, ani jako aktualizacja. Nie wycofujemy jej z DSpace
    automatycznie, tylko alarmujemy."""
    powod = (
        f"praca ma status korekty „{status}”, ukryty na stronach BPP — "
        "nie wysłano jej do publicznego repozytorium"
    )
    try:
        sent = SentToDSpace.objects.get_for_rec(rec, uczelnia)
    except SentToDSpace.DoesNotExist:
        sent = None
    if sent is not None and sent.dspace_uuid:
        powod += (
            f". Uwaga: praca jest już w DSpace (UUID {sent.dspace_uuid}) i nie "
            "została stamtąd wycofana — sprawdź, czy powinna tam być"
        )
    logger.warning(
        "DSpace: wstrzymano wysyłkę rekordu %s (%s) do uczelni %s: %s",
        rec.pk,
        rec._meta.label,
        uczelnia.pk,
        powod,
    )
    return _wynik(
        uczelnia, "wstrzymano", powod, sent_id=sent.pk if sent is not None else None
    )


def _reconcile_bitstreams(client, item_uuid, aktualne, biezace):
    """Uzgodnij bitstreamy. Mutuje `biezace` (mapa str(id)→uuid) W MIEJSCU,
    żeby stan był znany nawet przy częściowej awarii.
    - nowe pliki (aktualne − biezace) → upload,
    - usunięte (biezace − aktualne) → delete w DSpace, potem usuń z mapy
      (gdy delete padnie, klucz zostaje → następny sync ponowi)."""
    # Wpis bez UUID (stary, odrzucony upload) — pliku w DSpace nie ma;
    # wgrywamy go ponownie, a bez pliku w BPP po prostu usuwamy z mapy.
    for el_id in [k for k, v in biezace.items() if not v]:
        del biezace[el_id]
    do_uploadu = set(aktualne) - set(biezace)
    if do_uploadu:
        bundle = client.ensure_bundle(item_uuid, "ORIGINAL")
        # deterministyczna kolejność (po id rosnąco) — żeby przy częściowej
        # awarii było jednoznaczne, co zdążyło się wgrać przed błędem
        for el_id in sorted(do_uploadu, key=int):
            biezace[el_id] = client.create_bitstream(bundle, aktualne[el_id])
    for el_id in sorted(set(biezace) - set(aktualne), key=int):
        client.delete_bitstream(biezace[el_id])
        del biezace[el_id]


def _backfill_handle(client, uczelnia, item_uuid, handle):
    """Handle to dodatek (link do repozytorium), nie krytyczny element synchro.
    Gdy go nie znamy (stary rekord / aktualizacja bez zapisanego handle),
    próbujemy go doczytać — ale błąd nie może wywrócić wysyłki. Gdy
    repozytorium nie używa handle, nie zapisujemy go wcale (link z UUID)."""
    if not uzywa_handle(uczelnia):
        return ""
    if handle or not item_uuid:
        return handle
    try:
        return client.fetch_handle(item_uuid) or ""
    except Exception:
        logger.warning(
            "DSpace: nie udało się pobrać handle dla itemu %s", item_uuid, exc_info=True
        )
        return ""


def _przeszkoda(rec, uczelnia):
    """Wynik, gdy rekordu w ogóle nie wysyłamy do DSpace tej uczelni
    (kosz, brak konfiguracji, ukryty status korekty); inaczej ``None``."""
    if getattr(rec, "deleted_at", None) is not None:
        # Rekord z kosza ma być w DSpace wycofany, nie aktualizowany
        # (patrz ``dspace_api/wycofanie.py``).
        return _wynik(uczelnia, "pominieto", "rekord jest w koszu")
    if not uczelnia.dspace_aktywny or not uczelnia.dspace_api_endpoint:
        return _wynik(uczelnia, "pominieto", "brak/nieaktywna konfiguracja DSpace")
    if (status_ukryty := _ukryty_status(rec, uczelnia)) is not None:
        return _wstrzymaj_ukryta(rec, uczelnia, status_ukryty)
    return None


def _aktualizuj_item(client, rec, uczelnia, sent, dc, mapowanie_pol, nadpisz):
    """Zaktualizuj metadane istniejącego itemu. Zwraca wynik „konflikt”
    (bez wysyłki), gdy w DSpace zmieniono pola zarządzane przez BPP,
    a ``nadpisz`` nie jest ustawione; po udanym PUT — ``None``.

    Bieżący stan itemu porównujemy z tym, co BPP wysłało ostatnio
    (``sent.baza_porownania``), w polach z ``pola_zarzadzane``."""
    item = client.pobierz_item(sent.dspace_uuid)
    baza = sent.baza_porownania
    zarzadzane = pola_zarzadzane(mapowanie_pol, baza, dc)
    if not nadpisz:
        pola = roznice(item.get("metadata"), baza, dc, zarzadzane)
        if pola:
            SentToDSpace.objects.zapisz_konflikt(rec, uczelnia, pola)
            logger.warning(
                "DSpace: konflikt przy aktualizacji rekordu %s (%s) w uczelni "
                "%s — w DSpace zmieniono pola %s",
                rec.pk,
                rec._meta.label,
                uczelnia.pk,
                ", ".join(sorted(pola)),
            )
            return _wynik(
                uczelnia,
                "konflikt",
                opis_konfliktu(pola),
                url=public_url_for_sent(sent) or "",
                sent_id=sent.pk,
            )
    # Dopiero teraz to jest próba wysyłki — konflikt nie zmienia
    # ``data_sent`` (bazy porównania starych rekordów).
    SentToDSpace.objects.create_or_update_before_upload(rec, uczelnia, dc)
    client.patch_item(sent.dspace_uuid, dc, zarzadzane=zarzadzane, item=item)
    return None


def _bez_zmian(sent, uczelnia):
    if sent.konflikt is not None:
        # BPP znów chce wysłać to, co wysłało ostatnio — nie ma czego
        # nadpisywać; zmiany wprowadzone w DSpace zostają.
        sent.konflikt = None
        sent.save(update_fields=["konflikt", "last_updated_on"])
    return _wynik(uczelnia, "bez_zmian", "dane bez zmian")


def _eksportuj_do_uczelni(rec, uczelnia, nadpisz=False):
    """``nadpisz`` — wyślij mimo zmian w DSpace w polach zarządzanych przez
    BPP (konflikt); tylko po jawnym potwierdzeniu użytkownika."""
    if (wynik := _przeszkoda(rec, uczelnia)) is not None:
        return wynik

    try:
        mapowanie = Mapowanie_DSpace.objects.get(
            uczelnia=uczelnia, charakter_formalny=rec.charakter_formalny
        )
    except Mapowanie_DSpace.DoesNotExist:
        return _wynik(
            uczelnia,
            "pominieto",
            f"charakter '{rec.charakter_formalny}' bez mapowania DSpace",
        )
    except AttributeError:
        return _wynik(uczelnia, "pominieto", "rekord bez charakteru formalnego")

    dc = adapter_for(
        rec,
        domyslny_jezyk=uczelnia.dspace_domyslny_jezyk_dc or "pl",
        uczelnia=uczelnia,
    ).to_dspace_dict(mapowanie_pol := mapowanie_pol_dla(uczelnia))
    aktualne = {str(el.id): el for el in jawne_pliki_rekordu(rec)}
    docelowe, nieustalone = kolekcje_z_regul(
        rec, uczelnia, wlascicielska=mapowanie.collection_uuid
    )

    try:
        sent = SentToDSpace.objects.get_for_rec(rec, uczelnia)
        istnieje_uuid = sent.dspace_uuid
        poprzednie = dict(sent.bitstreams)
        poprzedni_handle = sent.dspace_handle
        mapped = dict(sent.mapped_collections or {})
    except SentToDSpace.DoesNotExist:
        sent = None
        istnieje_uuid = None
        poprzednie = {}
        poprzedni_handle = ""
        mapped = {}

    if not SentToDSpace.objects.check_if_upload_needed(
        rec, uczelnia, dc, bitstream_ids=list(aktualne)
    ) and kolekcje_aktualne(mapped, docelowe, nieustalone):
        return _bez_zmian(sent, uczelnia)

    if not istnieje_uuid:
        SentToDSpace.objects.create_or_update_before_upload(rec, uczelnia, dc)

    biezace = dict(poprzednie)
    metadane_zapisane = False
    # Gdy item już istnieje w DSpace (utworzony teraz albo wcześniej), jego
    # UUID i handle muszą przetrwać błąd późniejszego kroku — inaczej
    # następna próba utworzyłaby w repozytorium drugi, zdublowany item.
    item_uuid = istnieje_uuid
    handle = poprzedni_handle
    try:
        client = DSpaceClient(uczelnia)
        client.authenticate()
        if istnieje_uuid:
            konflikt = _aktualizuj_item(
                client, rec, uczelnia, sent, dc, mapowanie_pol, nadpisz
            )
            if konflikt is not None:
                return konflikt
            status = "zaktualizowano"
        else:
            item_uuid, handle = client.create_item(mapowanie.collection_uuid, dc)
            status = "wyslano"
        metadane_zapisane = True
        handle = _backfill_handle(client, uczelnia, item_uuid, handle)
        _reconcile_bitstreams(client, item_uuid, aktualne, biezace)
        synchronizuj_kolekcje(client, item_uuid, docelowe, nieustalone, mapped)
        SentToDSpace.objects.mark_as_successful(
            rec,
            uczelnia,
            dspace_uuid=item_uuid,
            dspace_handle=handle,
            bitstreams=biezace,
            mapped_collections=mapped,
        )
        return _wynik(
            uczelnia,
            status,
            kolekcje=[str(mapowanie.collection_uuid), *sorted(docelowe)],
            url=url_rekordu(uczelnia, handle, item_uuid) or "",
        )
    except Exception as e:
        SentToDSpace.objects.mark_as_failed(
            rec,
            uczelnia,
            exception=traceback.format_exc(),
            bitstreams=biezace,
            mapped_collections=mapped,
            metadane_zapisane=metadane_zapisane,
            dspace_uuid=item_uuid,
            dspace_handle=handle or None,
        )
        return _wynik(uczelnia, "blad", str(e))
