from bpp.admin.helpers.pbn_api.common import (
    sprawdz_czy_ustawiono_wysylke_tego_charakteru_formalnego,
    sprawdz_wysylke_do_pbn_w_parametrach_uczelni,
    sprobuj_wyslac_do_pbn,
)
from bpp.models import Uczelnia
from pbn_api.exceptions import (
    BrakZdefiniowanegoObiektuUczelniaWSystemieError,
    NeedsPBNAuthorisationException,
)


class TextNotificator:
    def __init__(self, *args, **kw):
        self.output = []

    def info(self, msg, level="INFO"):
        self.output.append(f"{level} {msg}")

    def warning(self, msg):
        self.info(msg, level="WARNING")

    def error(self, msg):
        self.info(msg, level="ERROR")

    def success(self, msg):
        self.info(msg, level="SUCCESS")

    def as_text(self):
        return "\n".join(self.output)

    def as_list(self):
        return self.output


def sprobuj_wyslac_do_pbn_celery(
    user, obj, force_upload=False, pbn_client=None, uczelnia=None
):
    sprawdz_czy_ustawiono_wysylke_tego_charakteru_formalnego(obj.charakter_formalny)

    try:
        uczelnia = sprawdz_wysylke_do_pbn_w_parametrach_uczelni(
            # Caller (kolejka) przekazuje uczelnia=self.uczelnia; fallback to
            # single-install: .get() (przy >1 rzuca — multi-hosted ma podać).
            uczelnia or Uczelnia.objects.get()
        )
    except (
        BrakZdefiniowanegoObiektuUczelniaWSystemieError,
        Uczelnia.DoesNotExist,
    ) as e:
        # .get() rzuca DoesNotExist gdy 0 rekordow Uczelnia (dawne
        # get_default() zwracalo None -> param-check rzucal Brak...Error).
        # MultipleObjectsReturned (>1) celowo NIE jest tu lapane: multi-hosted
        # caller musi podac uczelnia jawnie, a glosny blad to sygnalizuje.
        raise ValueError("W systemie brak obiektu Uczelnia.") from e

    if uczelnia is False:
        raise ValueError("Wysyłka do PBN nie skonfigurowana w obiekcie Uczelnia")

    if pbn_client is None:
        # Token konta dla aplikacji PBN tej uczelni (każda ma własną). Brak
        # tokenu — bez pytania PBN: wpis kolejki czeka na zalogowanie do PBN
        # na stronie tej uczelni i rusza sam po nim. (Odmowa PBN innym
        # komunikatem niż „podaj token” kończyłaby wpis trwałym błędem.)
        token = user.pbn_token_dla(uczelnia)
        if not token:
            raise NeedsPBNAuthorisationException(
                None,
                None,
                f"Wymagana autoryzacja w PBN dla uczelni {uczelnia.skrot}",
            )
        pbn_client = uczelnia.pbn_client(token)

    notificator = TextNotificator()

    sent_data = sprobuj_wyslac_do_pbn(
        obj=obj,
        uczelnia=uczelnia,
        force_upload=force_upload,
        pbn_client=pbn_client,
        notificator=notificator,
        raise_exceptions=True,
    )

    return (sent_data, notificator.as_list())
