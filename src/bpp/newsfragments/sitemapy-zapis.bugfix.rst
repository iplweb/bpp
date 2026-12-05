Mapa strony dla wyszukiwarek (``/sitemap.xml`` i pliki
``/static/sitemap-*.xml.gz``) znowu odświeża się co noc. Na serwerach, gdzie
katalog plików statycznych leży poza katalogiem programu, komenda
``refresh_sitemap`` kończyła się błędem „Detected path traversal attempt”,
a wyszukiwarki dostawały starą mapę. Odnośniki w indeksie mapy prowadzą teraz
przez ``https://``.
