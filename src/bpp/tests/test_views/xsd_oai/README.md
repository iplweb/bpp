# Schematy XSD do testów `/oai/`

Kopie w repo, żeby testy działały bez sieci (`test_oai_xsd.py`). Różnią się od
oryginałów tylko białymi znakami na końcach linii (hook pre-commit).

| Plik | Źródło | Pobrano |
|---|---|---|
| `oai_dc.xsd` | <http://www.openarchives.org/OAI/2.0/oai_dc.xsd> | 2026-12-24 |
| `simpledc20021212.xsd` | <http://dublincore.org/schemas/xmls/simpledc20021212.xsd> | 2026-12-24 |
| `toolkit.xsd` | nasza minimalna deklaracja opisu, który MOAI dokleja w `Identify` | — |
| `oai-pmh-z-oai-dc.xsd` | nasz plik spinający oba schematy | — |

`OAI-PMH.xsd` i `xml.xsd` test bierze z `src/cerif_export/tests/xsd/`.
