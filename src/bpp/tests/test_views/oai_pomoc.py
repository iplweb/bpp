"""Wspólne narzędzia testów endpointu ``/oai/`` (OAI-PMH, format oai_dc)."""

from collections import defaultdict

from django.urls import reverse
from lxml import etree

from bpp.models import Charakter_Formalny

NS = {
    "oai": "http://www.openarchives.org/OAI/2.0/",
    "dc": "http://purl.org/dc/elements/1.1/",
}


def oai(client, **argumenty):
    """Zapytaj ``/oai/`` i zwróć korzeń XML-a. ``from_`` → ``from``.

    OAI-PMH zgłasza błędy protokołu w treści, zawsze ze statusem 200 — klient
    testowy Django rzuca przy tym każdy nieobsłużony wyjątek widoku.
    """
    argumenty = {k.rstrip("_"): v for k, v in argumenty.items()}
    res = client.get(reverse("bpp:oai"), argumenty)
    assert res.status_code == 200
    return etree.fromstring(res.content)


def lista(client, verb="ListIdentifiers", **argumenty):
    return oai(client, verb=verb, metadataPrefix="oai_dc", **argumenty)


def identyfikatory(korzen):
    return korzen.xpath("//oai:header/oai:identifier/text()", namespaces=NS)


def kod_bledu(korzen):
    """Kod jedynego błędu OAI w odpowiedzi albo ``None``."""
    kody = korzen.xpath("/oai:OAI-PMH/oai:error/@code", namespaces=NS)
    assert len(kody) <= 1
    return kody[0] if kody else None


def token(korzen):
    return korzen.findtext(".//oai:resumptionToken", namespaces=NS)


def ident(praca):
    return f"oai:testserver:{praca._meta.model_name}/{praca.pk}"


def pola_dc(rekord):
    """Pola Dublin Core rekordu: ``{"title": [...], ...}``, w kolejności z XML-a."""
    pola = defaultdict(list)
    for element in rekord.iterfind(".//dc:*", namespaces=NS):
        pola[etree.QName(element).localname].append(element.text)
    return dict(pola)


def charakter_w_oai(nazwa_w_primo="Artykuł"):
    """Charakter formalny widoczny w OAI (``/oai/`` pomija pustą nazwę Primo)."""
    return Charakter_Formalny.objects.get_or_create(
        skrot=f"OAI-{nazwa_w_primo}"[:10],
        defaults={"nazwa": f"OAI {nazwa_w_primo}", "nazwa_w_primo": nazwa_w_primo},
    )[0]


def ustaw_date_zmiany(praca, kiedy):
    """Ustaw ``ostatnio_zmieniony`` z pominięciem ``auto_now``."""
    type(praca).objects.filter(pk=praca.pk).update(ostatnio_zmieniony=kiedy)
