"""Nagłówek TEI w kształcie odpowiedzi GROBID 0.9 z /api/processHeaderDocument."""

TEI_ARTYKUL = """<?xml version="1.0" encoding="UTF-8"?>
<TEI xml:space="preserve" xmlns="http://www.tei-c.org/ns/1.0"
     xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <teiHeader xml:lang="en">
    <fileDesc>
      <titleStmt>
        <title level="a" type="main">Zastosowanie   metod
          uczenia maszynowego w bibliometrii</title>
      </titleStmt>
      <publicationStmt>
        <publisher>Wydawnictwo Testowe</publisher>
        <availability status="unknown"><licence/></availability>
        <date type="published" when="2023-05-12">12 May 2023</date>
      </publicationStmt>
      <sourceDesc>
        <biblStruct>
          <analytic>
            <author>
              <persName><forename type="first">Jan</forename>
                <forename type="middle">Maria</forename>
                <surname>Kowalski</surname></persName>
              <idno type="ORCID">0000-0001-2345-6789</idno>
              <affiliation key="aff0">
                <orgName type="department">Katedra Informatyki</orgName>
                <orgName type="institution">Uniwersytet Testowy</orgName>
              </affiliation>
            </author>
            <author>
              <persName><forename type="first">Anna</forename>
                <surname>Nowak</surname></persName>
            </author>
            <author>
              <orgName>Konsorcjum bez nazwiska</orgName>
            </author>
            <title level="a" type="main">Zastosowanie metod uczenia
              maszynowego w bibliometrii</title>
          </analytic>
          <monogr>
            <title level="j" type="main">Journal of Testing</title>
            <title level="j" type="abbrev">J. Test.</title>
            <idno type="ISSN">1234-5678</idno>
            <idno type="eISSN">8765-4321</idno>
            <imprint>
              <biblScope unit="volume">12</biblScope>
              <biblScope unit="issue">3</biblScope>
              <biblScope unit="page" from="101" to="115"/>
              <date type="published" when="2023"/>
            </imprint>
          </monogr>
          <idno type="DOI">10.1234/TEST.2023.001</idno>
        </biblStruct>
      </sourceDesc>
    </fileDesc>
    <profileDesc>
      <textClass>
        <keywords>
          <term>bibliometria</term>
          <term>uczenie maszynowe</term>
        </keywords>
      </textClass>
      <abstract>
        <div><p>Pierwszy akapit streszczenia.</p><p>Drugi akapit.</p></div>
      </abstract>
    </profileDesc>
  </teiHeader>
  <text xml:lang="en"></text>
</TEI>
"""

TEI_PUSTY = """<?xml version="1.0" encoding="UTF-8"?>
<TEI xmlns="http://www.tei-c.org/ns/1.0">
  <teiHeader><fileDesc><titleStmt/><sourceDesc><biblStruct>
    <analytic/><monogr><imprint/></monogr>
  </biblStruct></sourceDesc></fileDesc></teiHeader>
</TEI>
"""

#: Minimalny nagłówek pliku PDF — wystarcza do sprawdzenia sygnatury.
PDF_BAJTY = b"%PDF-1.4\n% testowy\n1 0 obj << >> endobj\ntrailer << >>\n%%EOF\n"
