-- Analiza pól „Adres WWW (płatny dostęp)” (www) i „Adres WWW (wolny dostęp)”
-- (public_www) w rekordach publikacji. Opis i wyniki:
-- docs/deweloper/analiza-pol-www-2026-12.md
--
-- Tylko odczyt (poza widokiem tymczasowym, który znika z końcem sesji).
-- Można uruchomić na żywej bazie: `uv run python src/manage.py dbshell
-- < bin/analiza-pol-www.sql` albo przez bin/analiza-pol-www.py na kopii
-- zapasowej. Każde zapytanie zaczyna się od znacznika `-- name: …`, po którym
-- skrypt w Pythonie rozpoznaje wyniki.
--
-- Liczymy tylko rekordy spoza kosza (deleted_at IS NULL).

-- name: widok
CREATE TEMP VIEW analiza_www AS
WITH rekordy AS (
    SELECT 'wydawnictwo_ciagle'::text AS typ, w.id, w.rok, w.www, w.public_www, w.doi,
           l.skrot AS licencja, t.skrot AS tryb
      FROM bpp_wydawnictwo_ciagle w
      LEFT JOIN bpp_licencja_openaccess l ON l.id = w.openaccess_licencja_id
      LEFT JOIN bpp_tryb_openaccess_wydawnictwo_ciagle t
             ON t.id = w.openaccess_tryb_dostepu_id
     WHERE w.deleted_at IS NULL
    UNION ALL
    SELECT 'wydawnictwo_zwarte', w.id, w.rok, w.www, w.public_www, w.doi,
           l.skrot, t.skrot
      FROM bpp_wydawnictwo_zwarte w
      LEFT JOIN bpp_licencja_openaccess l ON l.id = w.openaccess_licencja_id
      LEFT JOIN bpp_tryb_openaccess_wydawnictwo_zwarte t
             ON t.id = w.openaccess_tryb_dostepu_id
     WHERE w.deleted_at IS NULL
    UNION ALL
    SELECT 'praca_doktorska', id, rok, www, public_www, doi, NULL, NULL
      FROM bpp_praca_doktorska WHERE deleted_at IS NULL
    UNION ALL
    SELECT 'praca_habilitacyjna', id, rok, www, public_www, doi, NULL, NULL
      FROM bpp_praca_habilitacyjna WHERE deleted_at IS NULL
    UNION ALL
    SELECT 'patent', id, rok, www, public_www, NULL, NULL, NULL
      FROM bpp_patent WHERE deleted_at IS NULL
),
oczyszczone AS (
    SELECT typ, id, rok, btrim(coalesce(www, '')) AS www,
           btrim(coalesce(public_www, '')) AS public_www,
           nullif(btrim(coalesce(doi, '')), '') AS doi, licencja, tryb
      FROM rekordy
),
-- Adres „znormalizowany” do porównania: bez schematu, bez „www.”, bez
-- końcowego ukośnika, małe litery, dx.doi.org = doi.org.
znormalizowane AS (
    SELECT *,
           regexp_replace(regexp_replace(regexp_replace(lower(www),
               '^[a-z]+://(www\.)?', ''), '^dx\.doi\.org/', 'doi.org/'),
               '/+$', '') AS n_www,
           regexp_replace(regexp_replace(regexp_replace(lower(public_www),
               '^[a-z]+://(www\.)?', ''), '^dx\.doi\.org/', 'doi.org/'),
               '/+$', '') AS n_public_www
      FROM oczyszczone
)
SELECT typ, id, rok, www, public_www, doi, licencja, tryb,
       -- krótki identyfikator do przykładów: c123 = wydawnictwo ciągłe id 123
       CASE typ WHEN 'wydawnictwo_ciagle' THEN 'c' WHEN 'wydawnictwo_zwarte'
           THEN 'z' WHEN 'praca_doktorska' THEN 'd'
           WHEN 'praca_habilitacyjna' THEN 'h' ELSE 'p' END || id AS rekord,
       regexp_replace(lower(substring(www FROM
           '^[A-Za-z][A-Za-z0-9+.-]*://(?:[^@/]*@)?([^/:?#]+)')),
           '^(www|dx)\.', '') AS domena_www,
       regexp_replace(lower(substring(public_www FROM
           '^[A-Za-z][A-Za-z0-9+.-]*://(?:[^@/]*@)?([^/:?#]+)')),
           '^(www|dx)\.', '') AS domena_public_www,
       CASE
           WHEN www = '' AND public_www = '' THEN 'zadne'
           WHEN public_www = '' THEN 'tylko_www'
           WHEN www = '' THEN 'tylko_public_www'
           WHEN www = public_www THEN 'oba_identyczne'
           WHEN n_www = n_public_www THEN 'oba_rownowazne'
           ELSE 'oba_rozne'
       END AS kategoria,
       (licencja IS NOT NULL OR tryb IS NOT NULL) AS oa
  FROM znormalizowane;

-- name: kategorie
-- Liczba rekordów w każdej kategorii, w podziale na typ rekordu.
SELECT typ,
       count(*) AS razem,
       count(*) FILTER (WHERE kategoria = 'tylko_www') AS tylko_www,
       count(*) FILTER (WHERE kategoria = 'tylko_public_www') AS tylko_public_www,
       count(*) FILTER (WHERE kategoria = 'oba_identyczne') AS oba_identyczne,
       count(*) FILTER (WHERE kategoria = 'oba_rownowazne') AS oba_rownowazne,
       count(*) FILTER (WHERE kategoria = 'oba_rozne') AS oba_rozne,
       count(*) FILTER (WHERE kategoria = 'zadne') AS zadne
  FROM analiza_www
 GROUP BY typ
 ORDER BY typ;

-- name: oa
-- Pola OpenAccess (licencja lub tryb dostępu) a to, które pole adresu jest
-- wypełnione. Tylko wydawnictwa ciągłe i zwarte (inne typy nie mają pól OA).
SELECT kategoria,
       count(*) AS razem,
       count(*) FILTER (WHERE licencja IS NOT NULL) AS z_licencja,
       count(*) FILTER (WHERE tryb IS NOT NULL) AS z_trybem,
       count(*) FILTER (WHERE oa) AS z_licencja_lub_trybem,
       count(*) FILTER (WHERE doi IS NOT NULL) AS z_doi
  FROM analiza_www
 WHERE typ IN ('wydawnictwo_ciagle', 'wydawnictwo_zwarte')
 GROUP BY kategoria
 ORDER BY kategoria;

-- name: pary_domen
-- Rekordy z dwoma różnymi adresami: najczęstsze pary domen (płatny → wolny)
-- z przykładowymi identyfikatorami rekordów.
SELECT coalesce(domena_www, '(bez domeny)') AS domena_www,
       coalesce(domena_public_www, '(bez domeny)') AS domena_public_www,
       count(*) AS ile,
       count(*) FILTER (WHERE oa) AS z_oa,
       string_agg(rekord, ', ' ORDER BY id DESC)
           FILTER (WHERE nr <= 3) AS przyklady
  FROM (
      SELECT *,
             row_number() OVER (PARTITION BY domena_www, domena_public_www
                                ORDER BY id DESC) AS nr
        FROM analiza_www WHERE kategoria = 'oba_rozne'
  ) x
 GROUP BY 1, 2
 ORDER BY ile DESC, 1, 2
 LIMIT 15;

-- name: domeny_www
-- Najczęstsze domeny w polu płatnym (rekordy, gdzie wypełnione jest tylko ono).
SELECT coalesce(domena_www, '(bez domeny)') AS domena, count(*) AS ile,
       count(*) FILTER (WHERE oa) AS z_oa
  FROM analiza_www WHERE kategoria = 'tylko_www'
 GROUP BY 1 ORDER BY ile DESC, 1 LIMIT 10;

-- name: domeny_public_www
-- Najczęstsze domeny w polu wolnym (rekordy, gdzie wypełnione jest tylko ono).
SELECT coalesce(domena_public_www, '(bez domeny)') AS domena, count(*) AS ile,
       count(*) FILTER (WHERE oa) AS z_oa
  FROM analiza_www WHERE kategoria = 'tylko_public_www'
 GROUP BY 1 ORDER BY ile DESC, 1 LIMIT 10;

-- name: oa_tylko_platny
-- Rekordy z licencją/trybem OA, a z adresem tylko w polu płatnym: domeny.
SELECT coalesce(domena_www, '(bez domeny)') AS domena, count(*) AS ile
  FROM analiza_www WHERE kategoria = 'tylko_www' AND oa
 GROUP BY 1 ORDER BY ile DESC, 1 LIMIT 10;

-- name: rodzaj_roznicy
-- Rekordy z dwoma różnymi adresami: na czym polega różnica. „PDF” = adres
-- pliku lub pobierania (.pdf, /download/, /pdf/, /bitstream/ itp.).
SELECT rodzaj, count(*) AS ile, count(*) FILTER (WHERE oa) AS z_oa
  FROM (
      SELECT oa,
             CASE
                 WHEN public_www ~* '(\.pdf($|[?#])|/download|/pdf/|/bitstream/|/files/)'
                  AND www !~* '(\.pdf($|[?#])|/download|/pdf/|/bitstream/|/files/)'
                     THEN 'wolny = PDF/pobieranie, płatny = strona'
                 WHEN www ~* '(\.pdf($|[?#])|/download|/pdf/|/bitstream/|/files/)'
                  AND public_www !~* '(\.pdf($|[?#])|/download|/pdf/|/bitstream/|/files/)'
                     THEN 'płatny = PDF/pobieranie, wolny = strona'
                 WHEN domena_www = domena_public_www
                     THEN 'ta sama domena, inna ścieżka'
                 WHEN domena_www LIKE '%doi.org' OR domena_public_www LIKE '%doi.org'
                     THEN 'jedno z pól to doi.org'
                 ELSE 'różne domeny'
             END AS rodzaj
        FROM analiza_www WHERE kategoria = 'oba_rozne'
  ) x
 GROUP BY rodzaj ORDER BY ile DESC;

-- name: lata
-- Rekordy z oboma polami wypełnionymi według roku publikacji.
SELECT CASE WHEN rok <= 2015 THEN 'do 2015'
            WHEN rok <= 2020 THEN '2016–2020'
            ELSE 'od 2021' END AS lata,
       count(*) FILTER (WHERE kategoria IN ('oba_identyczne', 'oba_rownowazne'))
           AS oba_identyczne,
       count(*) FILTER (WHERE kategoria = 'oba_rozne') AS oba_rozne,
       count(*) FILTER (WHERE kategoria = 'tylko_www') AS tylko_www,
       count(*) FILTER (WHERE kategoria = 'tylko_public_www') AS tylko_public_www
  FROM analiza_www
 GROUP BY 1 ORDER BY min(rok);
