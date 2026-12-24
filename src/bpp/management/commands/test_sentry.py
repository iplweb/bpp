"""Testowe zgłoszenie do GlitchTipa/Sentry z fałszywymi danymi osobowymi.

Procedura sprawdzenia, czy czyszczenie danych osobowych działa na żywym
serwerze (po aktualizacji sentry-sdk, zmianie ``bpp.sentry_config`` albo
GlitchTipa):

1. ``python src/manage.py test_sentry`` (na serwerze:
   ``docker compose exec appserver python src/manage.py test_sentry``),
2. w GlitchTipie otwórz zgłoszenie „TEST czyszczenia danych osobowych
   [<znacznik>]” (środowisko ``test`` — alerty produkcyjne nie startują),
3. żadna z wartości wypisanych przez polecenie nie może wystąpić
   w zdarzeniu; w ich miejscu są ``[Filtered]``, ``[email]``, ``[pesel]``…

Wszystkie dane są fałszywe (PESEL i IBAN to przykłady z dokumentacji,
karta — numer testowy Visa). Wartości składamy z kawałków, żeby w całości
nie wystąpiły w kodzie źródłowym ramki — ten celowo nie jest czyszczony.
"""

import uuid

import sentry_sdk
from django.core.management.base import BaseCommand, CommandError


def falszywe_dane():
    """Fałszywe dane osobowe i sekrety, które NIE mogą dotrzeć do GlitchTipa."""
    return {
        "haslo": "Tajne" + "Haslo-123",
        "token": "tok" + "en-abc-987",
        "pbn_token": "pbn" + "-sekret-555",
        "email": "jan.testowy" + "@uczelnia.example",
        "pesel": "4405140" + "1359",
        "iban": "PL61 1090 1014 " + "0000 0712 1981 2874",
        "karta": "4111 1111 " + "1111 1111",
        "ip": "10.20." + "30.40",
        "bearer": "Bearer " + "eyJhbGciOiJIUzI1NiJ9.testowy",
        "haslo_w_url": "https://jan:" + "haslo-url-42@pbn.example/api",
    }


def _symulowany_blad(formularz, kontakt, naglowki):
    """Rzuca wyjątek z danymi osobowymi w komunikacie i zmiennych lokalnych."""
    raise RuntimeError(
        f"TEST czyszczenia danych osobowych: nie wysłano do {kontakt}, "
        f"PESEL {formularz['pesel']}"
    )


class Command(BaseCommand):
    help = (
        "Wysyła do GlitchTipa/Sentry testowe zgłoszenie z fałszywymi danymi "
        "osobowymi (PESEL, e-mail, hasło, IBAN, karta, IP, tokeny), żeby "
        "sprawdzić, czy dochodzą zamazane."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--srodowisko",
            default="test",
            help="Środowisko zdarzenia (domyślnie 'test': bez alertów produkcyjnych).",
        )

    def handle(self, *args, **options):
        if not sentry_sdk.get_client().is_active():
            raise CommandError(
                "Sentry nie działa: ustaw SENTRY_DSN (np. w .env) i uruchom ponownie."
            )

        znacznik = uuid.uuid4().hex[:8]
        dane = falszywe_dane()
        srodowisko = options["srodowisko"]

        def ustaw_srodowisko(event, hint):
            event["environment"] = srodowisko
            return event

        with sentry_sdk.new_scope() as scope:
            scope.add_event_processor(ustaw_srodowisko)
            scope.set_tag("bpp_test_sentry", znacznik)
            scope.set_user({"email": dane["email"], "ip_address": dane["ip"]})
            scope.set_extra("pbn_token", dane["pbn_token"])
            scope.set_extra("opis", f"kontakt {dane['email']}, konto {dane['iban']}")
            scope.add_breadcrumb(
                category="test",
                message=f"logowanie {dane['email']}",
                data={"password": dane["haslo"], "karta": dane["karta"]},
            )
            try:
                _symulowany_blad(
                    formularz={
                        "username": "jan",
                        "password": dane["haslo"],
                        "pesel": dane["pesel"],
                        "dane": {"token": dane["token"]},
                    },
                    kontakt=dane["email"],
                    naglowki={
                        "Authorization": dane["bearer"],
                        "X-Forwarded-For": dane["ip"],
                        "Referer": dane["haslo_w_url"],
                    },
                )
            except RuntimeError as e:
                e.args = (f"{e.args[0]} [{znacznik}]",)
                event_id = sentry_sdk.capture_exception(e)

        sentry_sdk.flush(timeout=10)

        self.stdout.write(
            f"Wysłano zdarzenie {event_id}, znacznik {znacznik}, "
            f"środowisko {srodowisko}."
        )
        self.stdout.write(
            "Sprawdź w GlitchTipie, że NIE ma w nim żadnej z tych wartości:"
        )
        for nazwa, wartosc in dane.items():
            self.stdout.write(f"  {nazwa}: {wartosc}")
        self.stdout.write(self.style.SUCCESS("Gotowe."))
