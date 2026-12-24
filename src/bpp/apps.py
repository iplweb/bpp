from django.apps import AppConfig


class BppConfig(AppConfig):
    name = "bpp"
    verbose_name = "BPP"

    def ready(self):
        from dal.views import BaseQuerySetView
        from django.apps import apps
        from django.contrib.auth.signals import user_logged_in, user_logged_out
        from django.db.models.signals import post_delete, post_migrate, post_save

        from . import (
            checks,  # noqa: F401
            signals,  # noqa: F401  (rejestruje receivery)
        )
        from .paginator_autocomplete import PaginatorBezLiczenia

        # Pola autouzupełniania (select2) bez ``COUNT(*)`` przy każdym
        # kliknięciu i literze — patrz ``bpp.paginator_autocomplete``.
        BaseQuerySetView.paginator_class = PaginatorBezLiczenia
        from .auth.microsoft_conf import ostrzez_superusera_o_tenancie_microsoft
        from .konta_bez_uczelni import ostrzez_superusera_po_zalogowaniu
        from .wylogowanie import komunikat_po_wylogowaniu

        # Rejestracja modeli w reversion (historia zmian) — także w procesach
        # bez admina (Celery, polecenia): importery i receiver kosza
        # sprawdzają ``reversion.is_registered`` i dla wersjonowanych modeli
        # zapisują rewizje zamiast samego ``LogEntry``. auth_server nie ma
        # reversion w INSTALLED_APPS.
        if apps.is_installed("reversion"):
            from . import wersjonowanie  # noqa: F401

        # „wydawca został dodany” zamiast „został(a)(-ło) dodany(-na)(-ne)”.
        if apps.is_installed("django.contrib.admin"):
            from .admin.helpers.komunikaty_rodzaj import zainstaluj

            zainstaluj()

        user_logged_in.connect(
            ostrzez_superusera_po_zalogowaniu,
            dispatch_uid="bpp.ostrzez_superusera_po_zalogowaniu",
        )
        user_logged_in.connect(
            ostrzez_superusera_o_tenancie_microsoft,
            dispatch_uid="bpp.ostrzez_superusera_o_tenancie_microsoft",
        )
        user_logged_out.connect(
            komunikat_po_wylogowaniu,
            dispatch_uid="bpp.komunikat_po_wylogowaniu",
        )

        # Only register post_migrate signal when dbtemplates is available
        # (auth_server uses minimal INSTALLED_APPS without dbtemplates)
        if apps.is_installed("dbtemplates"):
            from bpp.system import odtworz_grupy

            post_migrate.connect(odtworz_grupy, sender=self)

        if apps.is_installed("siteblog"):
            from bpp.views.browse import invalidate_uczelnia_cache_on_article_change

            post_save.connect(
                invalidate_uczelnia_cache_on_article_change,
                sender=apps.get_model("siteblog", "Article"),
                dispatch_uid="bpp.invalidate_uczelnia_cache_on_article_change",
            )
            post_delete.connect(
                invalidate_uczelnia_cache_on_article_change,
                sender=apps.get_model("siteblog", "Article"),
                dispatch_uid="bpp.invalidate_uczelnia_cache_on_article_delete",
            )
            # FD 669: tłumaczenia artykułów (siteblog >= 0.3) też zmieniają
            # stronę główną.
            for sygnal, nazwa in ((post_save, "change"), (post_delete, "delete")):
                sygnal.connect(
                    invalidate_uczelnia_cache_on_article_change,
                    sender=apps.get_model("siteblog", "ArticleTranslation"),
                    dispatch_uid=f"bpp.invalidate_uczelnia_cache_on_translation_{nazwa}",
                )

        # FD 669: tłumaczenia z panelu (``bpp.Tlumaczenie``) przed ``.po``.
        from . import tlumaczenia_z_bazy

        tlumaczenia_z_bazy.zainstaluj()
        tlumaczenie_model = apps.get_model("bpp", "Tlumaczenie")
        post_save.connect(
            tlumaczenia_z_bazy.uniewaznij,
            sender=tlumaczenie_model,
            dispatch_uid="bpp.tlumaczenia_z_bazy.zapis",
        )
        post_delete.connect(
            tlumaczenia_z_bazy.uniewaznij,
            sender=tlumaczenie_model,
            dispatch_uid="bpp.tlumaczenia_z_bazy.usuniecie",
        )

        # Po każdym ``migrate``: zgłoś modele unmanaged bez tabeli/widoku
        # w bazie (patrz ``bpp.relacje_unmanaged``). Bez ``sender`` — handler
        # sam czeka na ostatnią aplikację, żeby inne handlery zdążyły
        # odtworzyć swoje widoki.
        from .relacje_unmanaged import zglos_braki_po_migracji

        post_migrate.connect(
            zglos_braki_po_migracji,
            dispatch_uid="bpp.zglos_braki_relacji_unmanaged",
        )

        self._podepnij_inwalidacje_cache_publicznego()

        # Ensure BppUserAdmin takes precedence over microsoft_auth's UserAdmin
        self._register_bpp_user_admin()

        # Naprawa clobberingu faviconów między tenantami (multi-host).
        # Tylko gdy biblioteka jest zainstalowana — authserver ma minimalne
        # INSTALLED_APPS bez "favicon" (patrz django_bpp.settings.auth_server).
        if apps.is_installed("favicon"):
            self._patch_favicon_save_per_site()
            self._podepnij_wersje_faviconu()

        # django-easy-audit pobiera poprzednia wersje wiersza przez
        # `sender.objects`, wiec na modelach soft-delete wywraca `restore()`
        # (wiersz jest wtedy jeszcze skasowany -> DoesNotExist). Podmieniamy
        # handler na wersje uzywajaca `_base_manager`. Pelne uzasadnienie,
        # zakres bledu i stan zgloszenia upstream: bpp/easyaudit_shim.py.
        if apps.is_installed("easyaudit"):
            from bpp.easyaudit_shim import zainstaluj

            zainstaluj()

        # Receivery soft-delete -> SoftDeleteLog + kolejka PBN (faza 06).
        # Podpięte bez `sender=`, czyli obejmują KAŻDY model soft-delete —
        # dodanie kolejnego nie wymaga dopisywania nic tutaj.
        from bpp.receivers import soft_delete as soft_delete_receivers

        soft_delete_receivers.register()

        # Historia slugów: dawny adres strony autora/jednostki/… → 301.
        from bpp.stary_slug import podepnij_receivery

        podepnij_receivery()

        # Klient Redisa cacheops od razu, nie przy pierwszym żądaniu: równoległe
        # pierwsze żądania w świeżym workerze zrywały sobie połączenia
        # (szczegóły w bpp/cacheops_klient.py). Bez warunku na INSTALLED_APPS:
        # dekorator @cached używa tego klienta także tam, gdzie aplikacji
        # cacheops nie ma (testy, auth_server); utworzenie nie łączy z Redisem.
        from bpp.cacheops_klient import utworz_klienta_cacheops

        utworz_klienta_cacheops()

        # Initialize Rollbar with global hostname handler
        from bpp.rollbar_config import configure_rollbar

        configure_rollbar()

        # Sentry/GlitchTip — tylko gdy ustawiony SENTRY_DSN (inaczej no-op).
        from bpp.sentry_config import configure_sentry

        configure_sentry()

    def _podepnij_wersje_faviconu(self):
        """Każda zmiana ikony unieważnia cache faviconu (bpp/favicon_wersja.py)."""
        from django.apps import apps
        from django.db.models.signals import post_delete, post_save

        from bpp.favicon_wersja import podbij

        for model in (
            apps.get_model("favicon", "Favicon"),
            apps.get_model("favicon", "FaviconImg"),
            apps.get_model("bpp", "Uczelnia"),
        ):
            for nazwa, sygnal in (("save", post_save), ("delete", post_delete)):
                sygnal.connect(
                    podbij,
                    sender=model,
                    dispatch_uid=f"bpp.favicon_wersja.{model.__name__}.{nazwa}",
                )

    def _patch_favicon_save_per_site(self):
        """Zawęź „gaszenie pozostałych faviconów" w ``Favicon.save`` do site'u.

        Ograniczenie third-party (``django-favicon-plus-reloaded``):
        ``Favicon.save()`` robi ``Favicon.on_site.exclude(pk=self.pk).update(
        isFavicon=False)``, a ``on_site`` to ``CurrentSiteManager`` filtrujący
        po LITERALNYM ``settings.SITE_ID``. W multi-host BPP zapis favicona
        DOWOLNEGO tenanta gasi więc ``isFavicon`` faviconom site'u o ``SITE_ID``
        (realnej uczelni) — niezależnie od tego, czyj favicon zapisujemy.
        Efekt: utworzenie favicona tenanta B kasuje favicon tenanta A spod
        ``SITE_ID``.

        Podmieniamy ``Favicon.save`` na wariant resetujący ``isFavicon`` TYLKO
        w obrębie ``self.site`` (``Favicon.objects.filter(site=self.site)``),
        nie globalnie po ``SITE_ID``. Patch obejmuje WSZYSTKIE ścieżki zapisu,
        w tym admin biblioteki (używa modelu ``Favicon`` wprost). Nie forkujemy
        biblioteki — to osobne przedsięwzięcie.
        """
        from favicon.models import Favicon

        if getattr(Favicon.save, "_bpp_per_site_patched", False):
            return

        def save(self, *args, **kwargs):
            # Odwzorowanie ``Favicon.save`` z biblioteki, z jedną różnicą:
            # reset ``isFavicon`` jest per ``self.site`` zamiast globalnego
            # ``on_site`` (po ``SITE_ID``) — patrz docstring metody.
            if self.isFavicon:
                Favicon.objects.filter(site=self.site).exclude(pk=self.pk).update(
                    isFavicon=False
                )

            super(Favicon, self).save(*args, **kwargs)

            if self.faviconImage:
                self.get_favicons(update=True)

        save._bpp_per_site_patched = True
        Favicon.save = save

    #: Modele, których zapis zmienia treść publicznych stron przeglądania
    #: objętych ``bpp.views.cache_publiczny.cache_publiczny``.
    MODELE_INWALIDUJACE_CACHE_PUBLICZNY = (
        # Rekordy i ich bezpośredni właściciele.
        "Wydawnictwo_Ciagle",
        "Wydawnictwo_Zwarte",
        "Patent",
        "Praca_Doktorska",
        "Praca_Habilitacyjna",
        "Autor",
        # FD#640: przypisania autora decydują, czy strona autora to pełny
        # profil, czy prosta strona „Autor spoza uczelni”. Importy dodają je
        # bez zapisu ``Autor``; bump i tak jest jeden na transakcję.
        "Autor_Jednostka",
        # FD#708: identyfikatory na stronie autora (wpis i słownik typów —
        # nazwa, szablon adresu, kolejność).
        "Identyfikator_Autora",
        "Typ_Identyfikatora_Autora",
        # Faza C (#438): „wydział" to jednostka top-level, więc `Jednostka`
        # wyżej pokrywa też zapisy wydziałów — osobny wpis odpadł z modelem.
        "Jednostka",
        "Zrodlo",
        "Uczelnia",
        # Motyw z konfiguratora wyglądu — adres jego CSS-a (ze skrótem treści)
        # jest w HTML-u każdej strony.
        "MotywWlasny",
        # Nakładka okolicznościowa (żałoba, święta) — włączenie ma być widać
        # od razu; początek i koniec wg daty załatwia klucz cache'a.
        "OkolicznoscWygladu",
        # Słowniki — ich nazwy trafiają do opisów bibliograficznych, więc
        # zmiana nazwy zmienia treść publicznych stron. Bez nich obietnica
        # „zapis w adminie unieważnia natychmiast" byłaby dla tych modeli
        # nieprawdziwa (odświeżałby je dopiero TTL).
        "Charakter_Formalny",
        "Typ_KBN",
        "Jezyk",
        "Wydawca",
        "Seria_Wydawnicza",
        "Status_Korekty",
        "Typ_Odpowiedzialnosci",
        # `Konferencja` CELOWO nie jest tu wymieniona — z tego samego powodu,
        # dla którego nie ma jej w CACHEOPS (settings/production.py):
        # `pbn_integrator.utils.conferences.integruj_konferencje` robi
        # bezwarunkowy save() na KAŻDYM wierszu, każdy w osobnym atomic().
        # Podpięta pod post_save oznaczałaby tyle bumpów generacji, ile
        # konferencji w PBN — czyli wyzerowanie CAŁEGO cache'a stron
        # publicznych na czas przebiegu integratora i zimny start po nim.
        # A zyskać nie ma czego: nazwa konferencji nie pojawia się w ŻADNYM
        # szablonie renderowanym przez widoki objęte cache'em (`lata`, `rok`,
        # `autorzy`, `zrodla`, `jednostki`, `praca`) — widok materializowany
        # `Rekord` niesie wyłącznie `konferencja_id`, nie nazwę. Inwalidacja
        # nie mogłaby więc naprawić żadnej nieświeżej strony. Gdyby kiedyś
        # nazwa konferencji trafiła na stronę publiczną, wróć tu — ale
        # najpierw napraw integrator („zapisuj tylko gdy się zmieniło").
    )

    #: Modele spoza aplikacji ``bpp`` (etykieta aplikacji, nazwa modelu),
    #: których zapis zmienia treść KAŻDEJ strony objętej cache'em:
    #: baner odliczania do przerwy technicznej jest w ``base.html``, a
    #: szablony z ``dbtemplates`` (np. stopka) edytuje się w adminie.
    #: ``siteblog.Article`` ma własny receiver
    #: (``invalidate_uczelnia_cache_on_article_change``).
    MODELE_SPOZA_BPP_INWALIDUJACE_CACHE_PUBLICZNY = (
        ("django_countdown", "SiteCountdown"),
        ("dbtemplates", "Template"),
        # FD 697: nazwy ze słowników osiągnięć artystycznych są na stronie
        # autora. Same osiągnięcia unieważniają cache w
        # ``osiagniecia_artystyczne.sygnaly`` (tylko gdy dotyczy to stron
        # publicznych — zgłoszenia pracowników nie kasują cache'u).
        ("osiagniecia_artystyczne", "Rodzaj_Osiagniecia"),
        ("osiagniecia_artystyczne", "Typ_Osiagniecia"),
        ("osiagniecia_artystyczne", "Zasieg_Osiagniecia"),
        ("osiagniecia_artystyczne", "Kraj"),
    )

    def _podepnij_inwalidacje_cache_publicznego(self):
        """Zapis w adminie ma NATYCHMIAST odświeżyć publiczne strony.

        Bez tego jedyną gwarancją świeżości byłby TTL. Inwalidujemy
        hurtowo (bump generacji), bo mapowanie „ten rekord → te URL-e"
        jest w BPP nietrywialne, a nadmiarowa inwalidacja jest bezpieczna
        (najwyżej kosztuje jedno przeliczenie strony).
        """
        from django.apps import apps
        from django.db.models.signals import post_delete, post_save

        from bpp.views.cache_publiczny import uniewaznij_cache_publiczny

        modele = [("bpp", nazwa) for nazwa in self.MODELE_INWALIDUJACE_CACHE_PUBLICZNY]
        modele += [
            (aplikacja, nazwa)
            for aplikacja, nazwa in self.MODELE_SPOZA_BPP_INWALIDUJACE_CACHE_PUBLICZNY
            # Okrojone INSTALLED_APPS (np. auth_server) mogą ich nie mieć.
            if apps.is_installed(aplikacja)
        ]

        for aplikacja, nazwa in modele:
            model = apps.get_model(aplikacja, nazwa)
            for etykieta, sygnal in (("save", post_save), ("delete", post_delete)):
                sygnal.connect(
                    uniewaznij_cache_publiczny,
                    sender=model,
                    dispatch_uid=(
                        f"bpp.cache_publiczny.{aplikacja}.{nazwa}.{etykieta}"
                    ),
                )

    def _register_bpp_user_admin(self):
        """Re-register BppUserAdmin to override any previous registrations."""

        # microsoft_auth at the currently used version modifies USER_MODEL admin form.
        # bpp.admin also wants to modify it. With the current Django module resolution,
        # the bpp.admin is imported, then bpp.apps.ready is called, then microsoft_auth.admin
        # is imported... this is something we don't want.
        #
        # So, we import the microsoft_auth.admin here so it gets executed and then we re-register
        # the module.

        from django.apps import apps

        if not apps.is_installed("microsoft_auth"):
            return

        try:
            from microsoft_auth import admin  # noqa
        except ImportError:
            # If there is no microsoft_auth module, this whole function is not actually needed.
            return

        from django.contrib import admin  # noqa

        from bpp.admin import BppUserAdmin
        from bpp.models import BppUser

        # Unregister any existing admin for BppUser
        if BppUser in admin.site._registry:
            admin.site.unregister(BppUser)

        # Register our BppUserAdmin
        admin.site.register(BppUser, BppUserAdmin)
