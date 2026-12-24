"""Raport i czyszczenie delegacji „Przedstawiaj w PBN jako” na superużytkownika.

Konto, które nie jest superużytkownikiem, nie powinno wysyłać do PBN tokenem
superużytkownika. Formularz użytkownika w adminie już nie pozwala ustawić
takiej delegacji osobie bez uprawnień superużytkownika, a ``get_pbn_user()``
ją pomija — ale wpisy sprzed tych zmian zostają w bazie. Komenda je wypisuje,
a z opcją ``--napraw`` czyści pole ``przedstawiaj_w_pbn_jako``.

Bez ``--napraw`` tylko raportuje.
"""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


def delegacje_na_superuzytkownika():
    """Konta, których delegacja PBN wskazuje superużytkownika (z pominięciem
    wyjątków z ``BppUser.delegacja_pbn_na_superuzytkownika``)."""
    qs = (
        get_user_model()
        .objects.filter(
            is_superuser=False,
            przedstawiaj_w_pbn_jako__is_superuser=True,
        )
        .select_related("przedstawiaj_w_pbn_jako")
        .order_by("username")
    )
    return [u for u in qs if u.delegacja_pbn_na_superuzytkownika()]


class Command(BaseCommand):
    help = (
        "Wypisuje konta (nie-superużytkowników) z „Przedstawiaj w PBN jako” "
        "ustawionym na superużytkownika; z --napraw czyści tę delegację."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--napraw",
            action="store_true",
            help="Wyczyść znalezione delegacje (domyślnie tylko raport).",
        )

    def handle(self, *args, napraw=False, **options):
        konta = delegacje_na_superuzytkownika()

        for u in konta:
            self.stdout.write(
                f"{u.username} (pk={u.pk}) -> {u.przedstawiaj_w_pbn_jako.username} "
                f"(pk={u.przedstawiaj_w_pbn_jako_id}, superużytkownik)"
            )

        if not konta:
            self.stdout.write("Brak delegacji PBN na superużytkownika.")
            return

        if not napraw:
            self.stdout.write(
                f"Znaleziono {len(konta)}. Uruchom z --napraw, aby wyczyścić."
            )
            return

        for u in konta:
            u.przedstawiaj_w_pbn_jako = None
            u.save(update_fields=["przedstawiaj_w_pbn_jako"])
        self.stdout.write(f"Wyczyszczono {len(konta)} delegacji.")
