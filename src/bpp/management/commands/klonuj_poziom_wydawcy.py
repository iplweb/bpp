from django.core.management import BaseCommand, CommandError

from bpp.kopiowanie_poziomow_wydawcow import zaplanuj_kopiowanie, zastosuj_kopiowanie


class Command(BaseCommand):
    help = "Klonuje poziomy wydawców z jednego roku na inny"

    def add_arguments(self, parser):
        parser.add_argument("rok_zrodlowy", type=int, help="Rok źródłowy (np. 2025)")
        parser.add_argument("rok_docelowy", type=int, help="Rok docelowy (np. 2026)")
        parser.add_argument(
            "--force",
            action="store_true",
            help="Nadpisz istniejące poziomy nawet jeśli są inne",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Pokaż co zostanie zrobione, bez zapisywania",
        )

    def handle(self, rok_zrodlowy, rok_docelowy, force, dry_run, verbosity, **options):
        try:
            plan = zaplanuj_kopiowanie(rok_zrodlowy, rok_docelowy)
        except ValueError as e:
            raise CommandError(str(e)) from e

        for r in plan.rozbieznosci:
            if force:
                self.stdout.write(
                    f"NADPISANO: {r.wydawca.nazwa} - "
                    f"zmieniono z {r.istniejacy.poziom} na {r.zrodlowy.poziom}"
                )
            else:
                self.stdout.write(
                    self.style.WARNING(
                        f"OSTRZEZENIE: {r.wydawca.nazwa} - "
                        f"istniejący poziom {r.istniejacy.poziom} != "
                        f"źródłowy {r.zrodlowy.poziom} "
                        f"(użyj --force aby nadpisać)"
                    )
                )

        if not dry_run:
            zastosuj_kopiowanie(plan, nadpisz_rozbieznosci=force)

        nadpisane = len(plan.rozbieznosci) if force else 0
        ostrzezenia = 0 if force else len(plan.rozbieznosci)

        # Podsumowanie
        prefix = "[DRY-RUN] " if dry_run else ""
        self.stdout.write(
            self.style.SUCCESS(
                f"\n{prefix}Podsumowanie klonowania {rok_zrodlowy} -> {rok_docelowy}:"
            )
        )
        self.stdout.write(f"  Utworzono: {len(plan.do_utworzenia)}")
        self.stdout.write(f"  Pominiętych (identyczny poziom): {plan.identyczne}")
        self.stdout.write(f"  Nadpisanych (--force): {nadpisane}")
        if plan.pominiete_aliasy:
            self.stdout.write(f"  Pominiętych (aliasy): {plan.pominiete_aliasy}")
        if ostrzezenia:
            self.stdout.write(
                self.style.WARNING(f"  Ostrzeżeń (różny poziom): {ostrzezenia}")
            )
