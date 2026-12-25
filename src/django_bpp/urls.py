import posixpath

from django.apps import apps
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LogoutView
from django.http import Http404
from django.urls import include, path, re_path
from django.urls import re_path as url
from django.views.decorators.cache import cache_page
from django.views.i18n import JavaScriptCatalog
from django.views.static import serve as static_serve
from formdefaults.views import SystemFormDefaultsView, UserFormDefaultsView
from loginas.views import user_login

from bpp.forms import MyAuthenticationForm
from bpp.views import favicon, przejscie_miedzy_uczelniami, robots_txt, root
from bpp.views.admin import (
    PatentTozView,
    WydawnictwoCiagleTozView,
    WydawnictwoZwarteTozView,
)
from bpp.views.browse import przekieruj_do_artykulu
from bpp.views.global_nav import global_nav_redir
from bpp.views.licencje import LicencjeView, licencje_txt
from bpp.views.mymultiseek import (
    BppMultiseekFormPage,
    BppMultiseekSaveForm,
    MultiseekToDjangoQLView,
    MyMultiseekExport,
    MyMultiseekResults,
    bpp_load_form,
    bpp_reenable_removed_by_hand,
    bpp_remove_by_hand,
    bpp_remove_from_removed_by_hand,
    zmien_rodzaj_raportu,
)
from bpp.views.sentry_tester import (
    test_403_view,
    test_500_view,
    test_exception_view,
    tylko_superuser,
)
from bpp.views.weryfikacja_google import weryfikacja_google
from django_bpp.freshdesk import widget_token_view
from django_bpp.health import health_check
from django_bpp.jezyk import ustaw_jezyk
from django_bpp.views import HTMXAwareLoginView
from dwuskladnikowe.logowanie import ADRES_DRUGIEGO_KROKU
from dwuskladnikowe.views import drugi_krok

admin.autodiscover()


def protected_media_serve(request, path, document_root=None):
    """Serve media files but block direct access to protected/ paths.

    Files in protected/ directory should only be accessible through authenticated
    views that use django-sendfile.

    Ścieżkę normalizujemy PRZED sprawdzeniem guardu — inaczej traversal typu
    ``public/../protected/tajne.pdf`` przechodzi (surowe ``startswith`` widzi
    ``public/``), a ``static_serve`` zwija ``..`` dopiero wewnątrz i serwuje
    plik z ``protected/``. ``normpath`` na pustej ścieżce daje ``"."``, więc
    dodatkowe ``lstrip("/")`` i porównanie do ``"protected"`` są bezpieczne.
    """
    norm = posixpath.normpath(path).lstrip("/")
    if norm == "protected" or norm.startswith("protected/"):
        raise Http404("Use the download endpoint")
    return static_serve(request, path, document_root)


urlpatterns = (
    [
        path(  # Kroki kreatora z własnymi widokami BPP („dane_demo", „pbn",
            # FD#499) — przed include silnika, żeby przykryć generyczny widok
            "setup/step/",
            include("bpp_setup_wizard.urls", namespace="bpp_setup_wizard"),
        ),
        path(  # Setup wizard URLs (engine from django-first-run-wizard;
            "setup/",
            include("first_run_wizard.urls", namespace="first_run_wizard"),
        ),
        # Widoki pakietu django-formdefaults: najpierw logowanie, potem
        # ``FormRepresentation`` z bazy (404 dla nieznanej nazwy i dla klasy,
        # której już nie ma, FD#528), dopiero na końcu import klasy. Nazwa
        # formularza z adresu nigdy nie trafia do importu bez tego sprawdzenia.
        path(
            "formdefaults/",
            include(
                (
                    [
                        path(
                            "edit/<path:form_full_name>/",
                            UserFormDefaultsView.as_view(),
                            name="user-edit",
                        ),
                        path(
                            "system-edit/<path:form_full_name>/",
                            SystemFormDefaultsView.as_view(),
                            name="system-edit",
                        ),
                    ],
                    "formdefaults",
                )
            ),
        ),
        path("", include("oauth_mcp.urls")),
        path("mcp/", include("mcp_server.urls", namespace="mcp_server")),
        url(r"^favicon\.ico$", favicon),
        path("licencje/", LicencjeView.as_view(), name="licencje"),
        path(
            "licencje/THIRD_PARTY_LICENSES.txt",
            licencje_txt,
            name="licencje_txt",
        ),
        path("test_403/", tylko_superuser(test_403_view)),
        path("test_500/", tylko_superuser(test_500_view)),
        path("test_exception/", tylko_superuser(test_exception_view)),
        # tinymce.urls (compressor/linklist/filebrowser) celowo NIE jest
        # montowane: widget HTMLField ładuje TinyMCE ze static, a
        # TINYMCE_COMPRESSOR/TINYMCE_FILEBROWSER są wyłączone.
        url(
            # Auth (redaktor + POST/CSRF) egzekwuje WprowadzanieDanychRequiredMixin
            # w samym TozView — bez owijki login_required (dawniej GET-mutacja).
            r"^admin/bpp/wydawnictwo_ciagle/toz/(?P<pk>[\d]+)/$",
            WydawnictwoCiagleTozView.as_view(),
            name="admin_bpp_wydawnictwo_ciagle_toz",
        ),
        url(
            r"^admin/bpp/wydawnictwo_zwarte/toz/(?P<pk>[\d]+)/$",
            WydawnictwoZwarteTozView.as_view(),
            name="admin_bpp_wydawnictwo_zwarte_toz",
        ),
        url(
            r"^admin/bpp/patent/toz/(?P<pk>[\d]+)/$",
            PatentTozView.as_view(),
            name="admin_bpp_patent_toz",
        ),
        # url(r'^admin/', include(admin.site.urls)),
        path("admin/", admin.site.urls),
        path(
            "admin-dashboard/",
            include("admin_dashboard.urls", namespace="admin_dashboard"),
        ),
        url(
            r"^integrator2/",
            include(("integrator2.urls", "integrator2"), namespace="integrator2"),
        ),
        path(
            "ewaluacja_liczba_n/",
            include(
                "ewaluacja_liczba_n.urls",
            ),
        ),
        path(
            "ewaluacja_common/",
            include("ewaluacja_common.urls"),
        ),
        path(
            "ewaluacja_metryki/",
            include(
                "ewaluacja_metryki.urls",
            ),
        ),
        path(
            "kompletnosc_polon/",
            include(
                "kompletnosc_polon.urls",
            ),
        ),
        path(
            "ewaluacja_optymalizacja/",
            include(
                "ewaluacja_optymalizacja.urls",
            ),
        ),
        path(
            "ewaluacja_optymalizuj_publikacje/",
            include(
                "ewaluacja_optymalizuj_publikacje.urls",
            ),
        ),
        path(
            "ewaluacja_dwudyscyplinowcy/",
            include(
                "ewaluacja_dwudyscyplinowcy.urls",
            ),
        ),
        url(
            r"^api/v1/",
            include(("api_v1.urls", "api_v1"), namespace="api_v1"),
        ),
        url(
            r"^api/v1/api-auth/",
            include("rest_framework.urls", namespace="rest_framework"),
        ),
        # Endpoint OAI-PMH z profilem OpenAIRE CRIS 1.2. Osobny od
        # `bpp:oai`, który serwuje oai_dc dla Primo — tamten zostaje bez
        # zmian, bo harvestują go biblioteki.
        path(
            "cerif-oai/",
            include(("cerif_export.urls", "cerif_export"), namespace="cerif_export"),
        ),
        path(
            "zglos_publikacje/",
            include(
                ("zglos_publikacje.urls", "zglos_publikacje"),
            ),
        ),
        # FD 697: zgłaszanie i strony osiągnięć artystycznych.
        path(
            "osiagniecia_artystyczne/",
            include("osiagniecia_artystyczne.urls"),
        ),
        path(
            "orcid/",
            include("orcid_integration.urls"),
        ),
        path(
            "pbn_api/",
            include("pbn_api.urls"),
        ),
        path(
            "pbn_export_queue/",
            include("pbn_export_queue.urls"),
        ),
        path(
            "pbn_import/",
            include("pbn_import.urls"),
        ),
        path(
            "polon/",
            include("polon_api.urls"),
        ),
        url(
            r"^import_pracownikow/",
            include(
                ("import_pracownikow.urls", "import_pracownikow"),
                namespace="import_pracownikow",
            ),
        ),
        url(
            r"^import_polon/",
            include(
                ("import_polon.urls", "import_polon"),
            ),
        ),
        url(
            r"^import_list_ministerialnych/",
            include(
                ("import_list_ministerialnych.urls", "import_list_ministerialnych"),
            ),
        ),
        url(
            r"^import_list_if/",
            include(
                ("import_list_if.urls", "import_list_if"),
                namespace="import_list_if",
            ),
        ),
        url(
            r"^import_dyscyplin/",
            include(
                ("import_dyscyplin.urls", "import_dyscyplin"),
                namespace="import_dyscyplin",
            ),
        ),
        url(
            r"^snapshot_odpiec/",
            include(
                "snapshot_odpiec.urls",
                namespace="snapshot_odpiec",
            ),
        ),
        url(
            r"^stan_systemu/",
            include(
                "stan_systemu.urls",
                namespace="stan_systemu",
            ),
        ),
        url(
            r"^nowe_raporty/",
            include(("nowe_raporty.urls", "nowe_raporty"), namespace="nowe_raporty"),
        ),
        path("raport_slotow/", include("raport_slotow.urls")),
        path(
            "ai-search/",
            include(("ai_search.urls", "ai_search"), namespace="ai_search"),
        ),
        url(r"^bpp/", include(("bpp.urls", "bpp"), namespace="bpp")),
        # ``siteblog.Article.get_absolute_url()`` reversuje
        # ``siteblog:article-detail``; artykuły pokazujemy na stronie uczelni,
        # więc pod tą nazwą stoi przekierowanie (GlitchTip BPP-44).
        path(
            "aktualnosci/",
            include(
                (
                    [
                        path(
                            "<slug:slug>/",
                            przekieruj_do_artykulu,
                            name="article-detail",
                        )
                    ],
                    "siteblog",
                )
            ),
        ),
        url(r"^oswiadczenia/", include("oswiadczenia.urls", namespace="oswiadczenia")),
        path(
            "komparator_pbn/",
            include("komparator_pbn.urls", namespace="komparator_pbn"),
        ),
        path(
            "pbn_downloader_app/",
            include("pbn_downloader_app.urls", namespace="pbn_downloader_app"),
        ),
        path(
            "uzgodnij-z-pbn/",
            include("pbn_uzgadnianie.urls", namespace="pbn_uzgadnianie"),
        ),
        path(
            "pbn-wysylka-oswiadczen/",
            include("pbn_wysylka_oswiadczen.urls", namespace="pbn_wysylka_oswiadczen"),
        ),
        path("rozbieznosci_dyscyplin/", include("rozbieznosci_dyscyplin.urls")),
        path("rozbieznosci/", include("rozbieznosci.urls")),
        path("komparator-pbn-udzialy/", include("komparator_pbn_udzialy.urls")),
        path("komparator-publikacji-pbn/", include("komparator_publikacji_pbn.urls")),
        path("komparator-zrodel-pbn/", include("pbn_komparator_zrodel.urls")),
        path(
            "deduplikator_autorow/",
            include(
                ("deduplikator_autorow.urls", "deduplikator_autorow"),
                namespace="deduplikator_autorow",
            ),
        ),
        path(
            "importer_autorow_pbn/",
            include(
                ("importer_autorow_pbn.urls", "importer_autorow_pbn"),
                namespace="importer_autorow_pbn",
            ),
        ),
        path(
            "przemapuj_prace_autora/",
            include(
                ("przemapuj_prace_autora.urls", "przemapuj_prace_autora"),
                namespace="przemapuj_prace_autora",
            ),
        ),
        path(
            "przemapuj-zrodla-pbn/",
            include(
                ("przemapuj_zrodla_pbn.urls", "przemapuj_zrodla_pbn"),
                namespace="przemapuj_zrodla_pbn",
            ),
        ),
        path(
            "przemapuj-zrodlo/",
            include(
                ("przemapuj_zrodlo.urls", "przemapuj_zrodlo"),
                namespace="przemapuj_zrodlo",
            ),
        ),
        path(
            "deduplikator-publikacji/",
            include(
                ("deduplikator_publikacji.urls", "deduplikator_publikacji"),
                namespace="deduplikator_publikacji",
            ),
        ),
        path(
            "deduplikator-zrodel/",
            include(
                ("deduplikator_zrodel.urls", "deduplikator_zrodel"),
                namespace="deduplikator_zrodel",
            ),
        ),
        # Centralny router django-liveops (live/cancel/restart dla KAŻDEJ
        # podklasy LiveOperation). op.get_absolute_url() reversuje
        # "liveops:live". Montowany raz.
        path("live/", include("liveops.urls")),
        path(
            "import_punktacji_zrodel/",
            include("import_punktacji_zrodel.urls"),
        ),
        path(
            "importer_publikacji/",
            include(
                (
                    "importer_publikacji.urls",
                    "importer_publikacji",
                ),
                namespace="importer_publikacji",
            ),
        ),
        # results/live-results/export: POST zapisuje formularz w sesji, więc
        # podlega ochronie CSRF (JS wyszukiwarki wysyła csrfmiddlewaretoken).
        url(
            r"^multiseek/results/$",
            MyMultiseekResults.as_view(
                registry=settings.MULTISEEK_REGISTRY,
                template_name="multiseek/results.html",
            ),
            name="multiseek:results",
        ),
        # Musi byc w przestrzeni /multiseek/ (root urlconf), PRZED include
        # ("multiseek.urls"), bo formularz POST-uje relatywnie ./do-djangoql/.
        # Nazwa jest top-level (nie bpp:...), bo trasa nie jest w bpp.urls.
        url(
            r"^multiseek/do-djangoql/$",
            MultiseekToDjangoQLView.as_view(),
            name="multiseek-do-djangoql",
        ),
        url(
            r"^multiseek/export/(?P<export_format>[\w-]+)/$",
            MyMultiseekExport.as_view(
                registry=settings.MULTISEEK_REGISTRY,
                template_name="multiseek/results.html",
            ),
            name="multiseek-export",
        ),
        url(
            r"^multiseek/rodzaj-raportu/$",
            zmien_rodzaj_raportu,
            name="multiseek-rodzaj-raportu",
        ),
        # Nadpisania upstreamowych load_form/save_form (kontrola właściciela
        # zapisanego formularza) i reenable-removed-ids (powrót do podglądu)
        # — MUSZĄ być PRZED include("multiseek.urls").
        url(
            r"^multiseek/load_form/(?P<search_form_pk>\d+)$",
            bpp_load_form,
            name="bpp-multiseek-load-form",
        ),
        url(
            r"^multiseek/reenable-removed-ids/$",
            bpp_reenable_removed_by_hand,
            name="bpp-multiseek-reenable-removed-ids",
        ),
        url(
            r"^multiseek/save_form/$",
            BppMultiseekSaveForm.as_view(registry=settings.MULTISEEK_REGISTRY),
            name="bpp-multiseek-save-form",
        ),
        # Strona formularza: wariant BPP (dawne etykiety pól w sesji, FD#527)
        # — PRZED include("multiseek.urls"), które ma tę samą ścieżkę.
        url(
            r"^multiseek/$",
            BppMultiseekFormPage.as_view(
                registry=settings.MULTISEEK_REGISTRY,
                template_name="multiseek/index.html",
            ),
            name="bpp-multiseek-index",
        ),
        # Usuwanie z wyników: warianty BPP (PK rekordu to para
        # „<content_type>_<id>”) — PRZED include("multiseek.urls"), którego
        # trasy ``<int:pk>`` zapisywały do sesji pojedynczą liczbę.
        url(
            r"^multiseek/remove-from-results/(?P<pk>\w+)$",
            bpp_remove_by_hand,
            name="remove_from_results",
        ),
        url(
            r"^multiseek/remove-from-removed-results/(?P<pk>\w+)$",
            bpp_remove_from_removed_by_hand,
            name="remove_from_removed_results",
        ),
        url(
            r"^multiseek/",
            include(("multiseek.urls", "multiseek"), namespace="multiseek"),
        ),
        url(
            r"^multiseek/live-results/$",
            MyMultiseekResults.as_view(
                registry=settings.MULTISEEK_REGISTRY,
                template_name="multiseek/live-results.html",
            ),
            name="live-results",
        ),
        # Z admin_tools montujemy tylko dashboard (zapis preferencji). Trasy
        # zakładek menu (admin_tools.menu.urls) nie są podpięte — BPP nie
        # używa zakładek (patrz django_bpp.menu.CustomMenu).
        url(r"^admin_tools/dashboard/", include("admin_tools.dashboard.urls")),
        url(r"^grappelli/", include("grappelli.urls")),
        path("health/", health_check, name="health"),
        path(
            "freshdesk/widget-token/",
            widget_token_view,
            name="freshdesk_widget_token",
        ),
        url(r"^$", root, name="root"),
        # Przełącznik języka PL / EN (FD 669), POST z polami language + next.
        path("jezyk/", ustaw_jezyk, name="set_language"),
        url(
            r"^messages/",
            # Widoki BPP (tylko POST), nazwy jak w messages_extends.urls.
            include("bpp.komunikaty_urls", namespace="messages_extends"),
        ),
        url(
            r"^.*/jsi18n/$",
            JavaScriptCatalog.as_view(
                packages=[
                    "multiseek",
                ]
            ),
        ),
        url(r"session_security/", include("session_security.urls")),
        url(r"^login/user/(?P<user_id>.+)/$", user_login, name="loginas-user-login"),
        # Przejście zalogowanego użytkownika na inną uczelnię (inną domenę).
        path(
            "przejdz-na-uczelnie/<int:uczelnia_id>/",
            przejscie_miedzy_uczelniami.przejdz_na_uczelnie,
            name="przejdz_na_uczelnie",
        ),
        path(
            "przejdz-na-uczelnie/<int:uczelnia_id>/token/",
            przejscie_miedzy_uczelniami.przejscie_wydaj_token,
            name="przejscie_wydaj_token",
        ),
        path(
            "przejscie-z-uczelni/anuluj/",
            przejscie_miedzy_uczelniami.przejscie_anuluj,
            name="przejscie_anuluj",
        ),
        path(
            "przejscie-z-uczelni/start/",
            przejscie_miedzy_uczelniami.przejscie_start,
            name="przejscie_start",
        ),
        path(
            "przejscie-z-uczelni/",
            przejscie_miedzy_uczelniami.przejscie_z_uczelni,
            name="przejscie_z_uczelni",
        ),
        url(
            r"^robots\.txt$",
            cache_page(60 * 60 * 24)(robots_txt),
            name="robots_txt",
        ),
        # url(r'^sitemap\.xml$', cache_page(7*24*3600)(sitemaps_views.index), {
        #     'sitemaps': django_bpp_sitemaps,
        #     'sitemap_url_name': 'sitemaps'
        # }, name='sitemap'),
        # url(r'^sitemap-(?P<section>.+)\.xml$',
        #     cache_page(7*24*3600)(sitemaps_views.sitemap), {'sitemaps': django_bpp_sitemaps},
        #     name='sitemaps'),
        # url(r'^sitemap\.xml', include('static_sitemaps.urls')),
        *(
            [path("", include("django_bpp.mapy_strony_urls"))]
            if getattr(settings, "ENABLE_SITEMAPS", True)
            else []
        ),
        # Przed webmaster_verification: ten zna tylko kod z ustawień serwera.
        url(
            r"^google(?P<code>[0-9a-f]{16})\.html$",
            weryfikacja_google,
            name="weryfikacja_google",
        ),
        url(r"", include("webmaster_verification.urls")),
        url(
            r"^global-nav-redir/(?P<param>.+)/$",
            global_nav_redir,
            name="global-nav-redir",
        ),
    ]
    + [
        re_path(
            r"^media/(?P<path>.*)$",
            protected_media_serve,
            {"document_root": settings.MEDIA_ROOT},
        ),
    ]
    + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
)


if "microsoft_auth" in getattr(settings, "INSTALLED_APPS", []):
    urlpatterns += [
        path(
            "microsoft/",
            include("bpp.auth.microsoft_urls", namespace="microsoft"),
        ),
    ]


# Logowanie OpenID Connect — addytywne, montowane tylko gdy apka aktywna.
# Trasy mozilla-django-oidc: oidc/authenticate/ (start), oidc/callback/ (powrót).
# Redirect URI do zarejestrowania w Keycloaku: https://<host>/oidc/callback/
if settings.OIDC_LOGIN_ENABLED:
    urlpatterns += [
        path("oidc/", include("mozilla_django_oidc.urls")),
        path(
            "oidc/",
            include(("oidc_integration.urls", "oidc_integration")),
        ),
    ]


urlpatterns += [
    path(ADRES_DRUGIEGO_KROKU.lstrip("/"), drugi_krok, name="logowanie_2fa"),
    path("bpp/profil/2fa/", include("dwuskladnikowe.urls")),
]


if settings.DEBUG and settings.DEBUG_TOOLBAR:
    from debug_toolbar.toolbar import debug_toolbar_urls

    urlpatterns += debug_toolbar_urls()


if settings.OIDC_LOGIN_ENABLED:
    #
    # Logowanie instytucjonalne przez OIDC (Keycloak). settings.OIDC_LOGIN_ENABLED
    # jest prawdą tylko gdy OIDC jest skonfigurowane (app instalowany zawsze, ale
    # routing/backend gateowane po wykryciu configu). OIDC to jeden realm na
    # proces, więc
    # logowanie jest wybierane PER-UCZELNIA: InstitutionalLoginView odbija na
    # Keycloaka tylko dla domeny uczelni o skrócie == OIDC_LOGIN_SKROT, dla
    # pozostałych domen używa Microsoftu (jeśli włączony, globalnie) albo
    # formularza BPP. Może współistnieć z microsoft_auth w jednym procesie.
    # Formularz BPP osobno pod local_login_form. Logout świadomy OIDC.
    #
    from django_bpp.views import InstitutionalLoginView
    from oidc_integration.views import BppOIDCAwareLogoutView

    urlpatterns += [
        url(
            r"^accounts/login/local/$",
            HTMXAwareLoginView.as_view(authentication_form=MyAuthenticationForm),
            name="local_login_form",
        ),
        url(
            r"^accounts/login/$",
            InstitutionalLoginView.as_view(),
            name="login_form",
        ),
        url(
            r"^logout/$",
            login_required(BppOIDCAwareLogoutView.as_view()),
            name="logout",
        ),
    ]
elif apps.is_installed("microsoft_auth"):
    #
    # Logowanie instytucjonalne przez Microsoft (globalne, jak dotąd): domyślne
    # logowanie odbija na Microsoft, formularz BPP osobno pod local_login_form.
    #
    from django_bpp.views import MicrosoftLoginRedirectView, MicrosoftLogoutView

    urlpatterns += [
        # Local login route - always available even with Microsoft auth
        url(
            r"^accounts/login/local/$",
            HTMXAwareLoginView.as_view(authentication_form=MyAuthenticationForm),
            name="local_login_form",
        ),
        # Default login redirects to Microsoft
        url(
            r"^accounts/login/$",
            MicrosoftLoginRedirectView.as_view(),
            name="login_form",
        ),
        url(
            r"^logout/$",
            MicrosoftLogoutView.as_view(),
            name="logout",
        ),
    ]
else:
    #
    # Brak logowania instytucjonalnego — własne logowanie hasłem z front-endu.
    #
    urlpatterns += [
        url(
            r"^accounts/login/$",
            HTMXAwareLoginView.as_view(authentication_form=MyAuthenticationForm),
            name="login_form",
        ),
        url(r"^logout/$", login_required(LogoutView.as_view()), name="logout"),
    ]

if apps.is_installed("password_policies"):
    from password_policies.views import (
        PasswordChangeDoneView,
        PasswordResetCompleteView,
        PasswordResetDoneView,
    )

    from django_bpp.forms import BppSetPasswordForm
    from django_bpp.reset_hasla import BppPasswordResetConfirmView
    from django_bpp.views import (
        RateLimitedPasswordResetFormView,
        SmartPasswordChangeView,
    )

    urlpatterns += [
        url(
            r"^password_change_done/$",
            PasswordChangeDoneView.as_view(),
            name="password_change_done",
        ),
        url(
            r"^password_change/$",
            SmartPasswordChangeView.as_view(),
            name="password_change",
        ),
        url(
            r"^password_reset/$",
            RateLimitedPasswordResetFormView.as_view(),
            name="password_reset",
        ),
        url(
            r"^password_reset_confirm/"
            r"([0-9A-Za-z_\-]+)/([0-9A-Za-z]{1,13})/([0-9A-Za-z-=_]{1,64})/$",
            BppPasswordResetConfirmView.as_view(form_class=BppSetPasswordForm),
            name="password_reset_confirm",
        ),
        url(
            # Po wejściu z linku token jest w sesji, a adres go nie zawiera.
            r"^password_reset_confirm/([0-9A-Za-z_\-]+)/ustaw-haslo/$",
            BppPasswordResetConfirmView.as_view(form_class=BppSetPasswordForm),
            name="password_reset_confirm_ustaw",
        ),
        url(
            r"^password_reset_done/$",
            PasswordResetDoneView.as_view(),
            name="password_reset_done",
        ),
        url(
            r"^password_reset_complete/$",
            PasswordResetCompleteView.as_view(),
            name="password_reset_complete",
        ),
    ]

#
# Auto-login endpoint dla dev stack-u (run-site / django-dev-helpers).
# `autologin_urlpatterns()` zwraca pusta liste gdy DJANGO_DEV_HELPERS_ENABLED
# nie jest ustawione, wiec na produkcji URL nie istnieje. Token przekazywany
# jest przez run-site CLI w zmiennej DEV_HELPERS_AUTOLOGIN_TOKEN, weryfikowany
# w widoku przez hmac.compare_digest.
#
try:
    from django_dev_helpers.urls import autologin_urlpatterns

    urlpatterns += autologin_urlpatterns()
except ImportError:
    # django-dev-helpers nie jest dostepne w niektorych srodowiskach
    # (np. produkcyjny obraz nie ciagnie dev-deps). To oczekiwane — autologin
    # i tak ma sens tylko lokalnie.
    pass


handler404 = "bpp.views.handler404"
handler500 = "bpp.views.handler500"
handler403 = "bpp.views.handler403"
