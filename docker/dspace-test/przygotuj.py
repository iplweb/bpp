"""Konto administratora już jest (create-administrator); tu: zbiorowość
i kolekcja testowa. Wypisuje UUID kolekcji. Uruchamiane z bin/dspace-test.sh."""

import sys

from dspace_rest_client.client import DSpaceClient

endpoint, email, haslo = sys.argv[1:4]
klient = DSpaceClient(
    api_endpoint=endpoint, username=email, password=haslo, fake_user_agent=True
)
if not klient.authenticate():
    sys.exit("Nie udało się zalogować do testowego DSpace")


def tytul(nazwa):
    return {"name": nazwa, "metadata": {"dc.title": [{"value": nazwa}]}}


zbiorowosc = klient.create_community(None, tytul("BPP test"))
kolekcja = klient.create_collection(zbiorowosc.uuid, tytul("Prace"))
print(kolekcja.uuid)
