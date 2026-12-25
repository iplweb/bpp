"""Odczyt metadanych SEO z wyrenderowanej strony — wspólne dla testów."""

import json
from html.parser import HTMLParser


class _Head(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta = {}
        self.kanoniczne = []
        self.jsonld = []
        self.tytul = ""
        self._w = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            self.meta[a.get("name") or a.get("property")] = a.get("content")
        elif tag == "link" and a.get("rel") == "canonical":
            self.kanoniczne.append(a["href"])
        elif tag == "title":
            self._w = "title"
        elif tag == "script" and a.get("type") == "application/ld+json":
            self._w = "ld"
            self.jsonld.append("")

    def handle_endtag(self, tag):
        self._w = None

    def handle_data(self, data):
        if self._w == "ld":
            self.jsonld[-1] += data
        elif self._w == "title":
            self.tytul += data


class Seo:
    """``meta``, ``kanoniczny``, ``tytul`` i węzły JSON-LD jednej strony."""

    def __init__(self, response):
        assert response.status_code == 200, response.status_code
        p = _Head()
        p.feed(response.content.decode("utf-8"))
        assert len(p.kanoniczne) <= 1, p.kanoniczne
        self.meta = p.meta
        self.tytul = " ".join(p.tytul.split())
        self.kanoniczny = p.kanoniczne[0] if p.kanoniczne else None
        self.wezly = []
        for surowy in p.jsonld:
            dane = json.loads(surowy)
            assert dane["@context"] == "https://schema.org"
            self.wezly += dane.get("@graph", [dane])

    def wezel(self, typ):
        pasujace = [w for w in self.wezly if w["@type"] == typ]
        assert len(pasujace) == 1, (typ, [w["@type"] for w in self.wezly])
        return pasujace[0]

    @property
    def okruszki(self):
        lista = self.wezel("BreadcrumbList")["itemListElement"]
        assert [e["position"] for e in lista] == list(range(1, len(lista) + 1))
        return [(e["name"], e["item"]) for e in lista]
