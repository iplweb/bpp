-- Widoki raportu rozbieżności dyscyplin. Odtwarzane przy KAŻDYM `migrate`
-- (sygnał post_migrate, rozbieznosci_dyscyplin/widoki.py) — to jedyne
-- źródło prawdy dla ich definicji. Zmieniasz widok: zmień ten plik, nie
-- pisz migracji (post_migrate nadpisałby jej wynik).
--
-- Czytają z bpp_rekord_mat i bpp_autorzy_mat, które migracje `bpp`
-- przebudowują przez DROP TABLE ... CASCADE — to po cichu kasuje te widoki.
--
-- Najpierw DROP (od widoku zależnego), potem CREATE: CREATE OR REPLACE VIEW
-- nie pozwala usunąć ani przemianować kolumny. Bez CASCADE — jeśli coś
-- spoza tej trójki zacznie od nich zależeć, chcemy błędu, a nie ciszy.

DROP VIEW IF EXISTS rozbieznosci_dyscyplin_rozbieznosciview;
DROP VIEW IF EXISTS rozbieznosci_dyscyplin_rozbiezneprzypisaniaview;
DROP VIEW IF EXISTS rozbieznosci_dyscyplin_brakprzypisaniaview;

CREATE VIEW rozbieznosci_dyscyplin_brakprzypisaniaview AS
SELECT ARRAY [
           bpp_rekord_mat.id[1],
           bpp_rekord_mat.id[2],
           bpp_autorzy_mat.autor_id]         AS id,
       bpp_rekord_mat.id                     AS rekord_id,
       bpp_rekord_mat.rok,
       bpp_autorzy_mat.autor_id,
       bpp_autorzy_mat.dyscyplina_naukowa_id AS dyscyplina_rekordu_id,
       NULL::integer                         AS dyscyplina_autora_id,
       NULL::integer                         AS subdyscyplina_autora_id
FROM bpp_rekord_mat,
     bpp_autorzy_mat
WHERE bpp_autorzy_mat.rekord_id = bpp_rekord_mat.id
  AND bpp_autorzy_mat.dyscyplina_naukowa_id IS NOT NULL
  AND bpp_rekord_mat.rok >= 2017
  AND NOT EXISTS(SELECT bpp_autor_dyscyplina.id
                 FROM bpp_autor_dyscyplina
                 WHERE rok = bpp_rekord_mat.rok
                   AND autor_id = bpp_autorzy_mat.autor_id);


CREATE VIEW rozbieznosci_dyscyplin_rozbiezneprzypisaniaview AS
SELECT ARRAY [
           bpp_rekord_mat.id[1],
           bpp_rekord_mat.id[2],
           bpp_autorzy_mat.autor_id]                 AS id,
       bpp_rekord_mat.id                             AS rekord_id,
       bpp_rekord_mat.rok,
       bpp_autorzy_mat.autor_id,
       bpp_autorzy_mat.dyscyplina_naukowa_id         AS dyscyplina_rekordu_id,
       bpp_autor_dyscyplina.dyscyplina_naukowa_id    AS dyscyplina_autora_id,
       bpp_autor_dyscyplina.subdyscyplina_naukowa_id AS subdyscyplina_autora_id

FROM bpp_autorzy_mat,
     bpp_autor_dyscyplina,
     bpp_rekord_mat

WHERE bpp_rekord_mat.id = bpp_autorzy_mat.rekord_id
  AND bpp_rekord_mat.rok >= 2017
  AND bpp_rekord_mat.id[1] IN (select id
                               from django_content_type
                               where app_label = 'bpp'
                                 and (model = 'wydawnictwo_zwarte' or model = 'wydawnictwo_ciagle'))
  AND bpp_rekord_mat.rok = bpp_autor_dyscyplina.rok
  AND bpp_autorzy_mat.autor_id = bpp_autor_dyscyplina.autor_id
  AND (
        bpp_autorzy_mat.dyscyplina_naukowa_id IS NULL
        OR (bpp_autorzy_mat.dyscyplina_naukowa_id IS DISTINCT FROM bpp_autor_dyscyplina.dyscyplina_naukowa_id and
            bpp_autorzy_mat.dyscyplina_naukowa_id  IS DISTINCT FROM bpp_autor_dyscyplina.subdyscyplina_naukowa_id));


CREATE VIEW rozbieznosci_dyscyplin_rozbieznosciview
AS
SELECT *
FROM rozbieznosci_dyscyplin_brakprzypisaniaview
UNION ALL
SELECT *
FROM rozbieznosci_dyscyplin_rozbiezneprzypisaniaview;
