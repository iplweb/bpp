import json

from django.contrib.contenttypes.models import ContentType

from pbn_api.adapters.wydawnictwo import WydawnictwoPBNAdapter
from pbn_api.management.commands.util import PBNBaseCommand


class Command(PBNBaseCommand):
    help = "pokaż kod JSON wygenerowany dla publikacji"

    def add_arguments(self, parser):
        super().add_arguments(parser)
        parser.add_argument("model_name")
        parser.add_argument("id", type=int)

    def handle(self, model_name, id, *args, **kw):
        obj = ContentType.objects.get(
            app_label="bpp", model=model_name
        ).get_object_for_this_type(id=id)
        # Komenda nie buduje klienta PBN, więc ``--uczelnia-id`` rozwiązujemy
        # sami: podgląd ma pokazać to, co pójdzie na profil tej uczelni
        # (przy kilku uczelniach — oświadczenia tylko jej autorów). Bez
        # ``--uczelnia-id`` — oświadczenia wszystkich autorów.
        uczelnia = None
        if self._pbn_uczelnia_id is not None:
            uczelnia = self._resolve_uczelnia(self._pbn_uczelnia_id)
        adapted = WydawnictwoPBNAdapter(obj, uczelnia=uczelnia)
        data = adapted.pbn_get_json()
        print(json.dumps(data, indent=4, sort_keys=True))
