"""Osiągnięcia artystyczne jako arkusz XLSX raportu autora (FD 697)."""

import tablib

NAGLOWKI = (
    "Tytuł",
    "Autorzy",
    "Dyscyplina",
    "Rodzaj",
    "Typ",
    "Rok realizacji",
    "Kraj realizacji",
    "Rok upublicznienia",
    "Kraj upublicznienia",
    "Zasięg",
    "Nagrody",
    "Kolekcje / miejsca",
    "Linki",
    "Widoczne publicznie",
)


def _lista(elementy):
    return "; ".join(str(e) for e in elementy)


def arkusz_osiagniec(osiagniecia):
    arkusz = tablib.Dataset(headers=NAGLOWKI, title="Osiągnięcia artystyczne")
    for o in osiagniecia:
        arkusz.append(
            (
                o.tytul,
                _lista(a.autor for a in o.autorzy_set.all()),
                o.dyscyplina.nazwa,
                str(o.rodzaj),
                str(o.typ or ""),
                o.rok_realizacji or "",
                str(o.kraj_realizacji or ""),
                o.rok_upublicznienia or "",
                str(o.kraj_upublicznienia or ""),
                str(o.zasieg or ""),
                _lista(
                    f"{n.nazwa_konkursu} ({n.rok})" if n.rok else n.nazwa_konkursu
                    for n in o.nagrody.all()
                ),
                _lista(o.kolekcje.all()),
                _lista(link.url for link in o.linki.all()),
                "tak" if o.widoczne_publicznie else "nie",
            )
        )
    return arkusz
