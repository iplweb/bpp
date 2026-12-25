from django.core.management import BaseCommand

from ai_search import schema_export


class Command(BaseCommand):
    help = (
        "Wypisuje na stdout wygenerowany (compact) opis schematu wysyłany do "
        "LLM — przydatne do ręcznej inspekcji treści oraz do zmierzenia "
        "rozmiaru (np. `| wc -c`)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--regenerate",
            action="store_true",
            help="Pomiń cache i zbuduj schemat od nowa (zapisze go też do cache).",
        )

    def handle(self, *args, **options):
        if options["regenerate"]:
            data = schema_export.regenerate()
        else:
            data = schema_export.schema_for_llm()
        self.stdout.write(data)
        self.stderr.write(f"# {len(data)} znaków")
