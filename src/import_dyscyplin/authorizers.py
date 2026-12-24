"""Kto może słuchać kanału WWW importu dyscyplin.

Kanał ma nazwę z ``channels_broadcast.core.convert_obj_to_channel_name``:
``import_dyscyplin.import_dyscyplin-<pk>``. Zadania z ``tasks.py`` wysyłają nim
przekierowanie po zakończeniu pracy, a strony importu proszą o niego przez
``?extraChannels=``.
"""

import re

from bpp.const import GR_WPROWADZANIE_DANYCH
from import_dyscyplin.models import Import_Dyscyplin

# Własny wzorzec zamiast ``get_obj_from_channel_name``: tamta funkcja sięga po
# obiekt DOWOLNEGO modelu i rzuca wyjątkami przy śmieciowej nazwie. Limit cyfr:
# najdłuższe liczby, które na pewno mieszczą się w kluczu głównym.
_KANAL_IMPORTU = re.compile(r"import_dyscyplin\.import_dyscyplin-([1-9][0-9]{0,17})")


def authorize_import_dyscyplin_channel(user, channel_name) -> bool:
    """Te same warunki, co na stronie importu (``views.py``): właściciel importu
    (``TylkoMojeMixin``) z grupy „wprowadzanie danych” albo superużytkownik
    (``GroupRequiredMixin``). Wszystko inne → ``False``, bez wyjątku.
    """
    if user is None or not getattr(user, "is_authenticated", False):
        return False

    pasuje = _KANAL_IMPORTU.fullmatch(str(channel_name))
    if pasuje is None:
        return False

    if not (
        user.is_superuser or user.groups.filter(name=GR_WPROWADZANIE_DANYCH).exists()
    ):
        return False

    return Import_Dyscyplin.objects.filter(pk=int(pasuje[1]), owner=user).exists()
