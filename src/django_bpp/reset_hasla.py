"""Token i widok potwierdzenia resetu hasła (GHSA-mg27-f6hp-rvm8).

``django-password-policies`` podpisuje w linku resetu wyłącznie kolumnę
``password`` i znacznik czasu — bez identyfikatora użytkownika. Konta
z identyczną wartością tej kolumny (np. pustą, jak konta zakładane kiedyś
przez logowanie Microsoft) miały więc identyczny podpis, a link z jednego
konta otwierał drugie po podmianie ``uid``.

BPP generuje i sprawdza token sam, przez ``PasswordResetTokenGenerator``
z Django: skrót obejmuje ``pk``, hash hasła, ``last_login`` i e-mail, więc
token jest związany z kontem i wygasa po zmianie hasła (link jednorazowy).
Format adresu (``uid/timestamp/signature``) zostaje bez zmian — token
``<ts_b36>-<hash>`` dzielimy na dwie części.
"""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.db import transaction
from django.http import HttpResponseRedirect
from django.http.request import split_domain_port
from django.urls import reverse
from django.utils import translation
from django.utils.decorators import method_decorator
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from password_policies.views import PasswordResetConfirmView


class BppPasswordResetTokenGenerator(PasswordResetTokenGenerator):
    key_salt = "django_bpp.reset_hasla.BppPasswordResetTokenGenerator"


token_resetu = BppPasswordResetTokenGenerator()


def ma_haslo_lokalne(user):
    """Czy konto ma ustawione hasło BPP (a nie puste lub nieużywalne).

    ``has_usable_password()`` z Django uznaje pusty ciąg za hasło używalne,
    dlatego pusty ciąg sprawdzamy osobno.
    """
    return bool(user.password) and user.has_usable_password()


def parametry_linku(user):
    """Zwraca ``(uid, timestamp, signature)`` do ``password_reset_confirm``."""
    timestamp, signature = token_resetu.make_token(user).split("-", 1)
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    return uid, timestamp, signature


def adres_strony_dla_linku(request):
    """Zwraca ``(domain, site_name)`` do linku w mailu resetu hasła.

    Link ma prowadzić na adres, pod którym użytkownik poprosił o reset
    (w instalacji wielouczelnianej — strona jego uczelni), a nie na domenę
    ``Site`` z ``SITE_ID``. Nagłówek ``Host`` nie jest jednak zaufany:

    - ``request.get_host()`` przepuszcza tylko hosty z ``ALLOWED_HOSTS``
      (inaczej ``DisallowedHost`` → 400),
    - ``ALLOWED_HOSTS`` zawiera też nazwy wewnętrzne (``appserver``,
      ``127.0.0.1``), więc host żądania trafia do linku wyłącznie, gdy jest
      publiczną nazwą instalacji: domeną któregoś ``Site`` albo pozycją
      ``DJANGO_BPP_HOSTNAMES``. W pozostałych przypadkach — domena ``Site``
      rozstrzygnięta dla żądania (fallback ``SITE_ID``), jak dotąd.

    Port z nagłówka ``Host`` trafia do linku tylko wtedy, gdy jest częścią
    skonfigurowanej nazwy (``Site.domain`` albo ``DJANGO_BPP_HOSTNAMES``
    z portem); w pozostałych przypadkach link dostaje samą nazwę hosta.
    """
    from django.contrib.sites.models import Site

    from bpp.models import Uczelnia

    host = request.get_host()
    hostname, _port = split_domain_port(host)
    publiczne = {h.lower() for h in getattr(settings, "DJANGO_BPP_HOSTNAMES", [])}

    site = Site.objects.filter(domain=host).first()
    if site is not None or host.lower() in publiczne:
        domain = host
    elif (site := Site.objects.filter(domain=hostname).first()) is not None or (
        hostname in publiczne
    ):
        domain = hostname
    else:
        site = Uczelnia.objects._site_dla_requestu(request)
        domain = site.domain if site is not None else hostname

    if site is not None and site.name:
        site_name = site.name
    else:
        uczelnia = Uczelnia.objects.get_for_request(request)
        site_name = uczelnia.nazwa if uczelnia is not None else domain
    return domain, site_name


def _wyslij_mail_resetu(user, kontekst, szablony, from_email, connection):
    from django.core.mail import EmailMultiAlternatives
    from django.template import loader

    c = dict(kontekst)
    c["uid"], c["timestamp"], c["signature"] = parametry_linku(user)
    c["email"] = user.email
    c["user"] = user
    with translation.override(c.get("jezyk") or settings.LANGUAGE_CODE):
        subject = loader.render_to_string(szablony["subject_template_name"], c)
        body = loader.render_to_string(szablony["email_template_name"], c)
        html = loader.render_to_string(szablony["email_html_template_name"], c)
    # Temat nie może zawierać znaków nowej linii.
    subject = "".join(subject.splitlines())
    msg = EmailMultiAlternatives(
        subject, body, from_email, [user.email], connection=connection
    )
    msg.attach_alternative(html, "text/html")
    msg.send()


def wyslij_maile_resetu(users, uczelnia, kontekst, szablony, from_email):
    """Wysyła maile z linkiem resetu do ``users``.

    Na produkcji poczta idzie przez kolejkę Celery (``djcelery_email``),
    która serializuje CAŁĄ treść wiadomości — z linkiem i tokenem — do
    argumentów zadania (broker, Flower, ponowienia). Dlatego przy włączonej
    kolejce do zadania idą tylko identyfikatory i dane strony, a token
    i treść powstają dopiero w workerze, który wysyła mail z pominięciem
    kolejki. Bez kolejki (dev, testy) — wysyłka od razu, jak dotąd.
    """
    from bpp.poczta import kolejka_poczty_wlaczona, polaczenie

    if kolejka_poczty_wlaczona():
        from bpp.tasks import wyslij_mail_resetu_hasla

        for user in users:
            wyslij_mail_resetu_hasla.delay(
                user.pk,
                uczelnia.pk if uczelnia is not None else None,
                kontekst,
                szablony,
                from_email,
            )
        return

    connection = polaczenie(uczelnia)
    for user in users:
        _wyslij_mail_resetu(user, kontekst, szablony, from_email, connection)


def wyslij_mail_resetu_w_workerze(user_pk, uczelnia_pk, kontekst, szablony, from_email):
    """Ciało zadania ``bpp.tasks.wyslij_mail_resetu_hasla``."""
    from bpp.models import Uczelnia
    from bpp.poczta import polaczenie_bez_kolejki

    user = get_user_model().objects.filter(pk=user_pk).first()
    if user is None or not user.is_active or not ma_haslo_lokalne(user):
        # Konto zmieniło się od zlecenia wysyłki — link i tak by nie działał.
        return
    uczelnia = None
    if uczelnia_pk is not None:
        uczelnia = Uczelnia.objects.filter(pk=uczelnia_pk).first()
    _wyslij_mail_resetu(
        user, kontekst, szablony, from_email, polaczenie_bez_kolejki(uczelnia)
    )


KLUCZ_SESJI = "_bpp_reset_hasla_token"


def link_wazny(user, token):
    """Czy ``token`` (``<ts>-<hash>``) otwiera reset hasła konta ``user``."""
    return (
        user is not None
        and user.is_active
        and ma_haslo_lokalne(user)
        and token_resetu.check_token(user, token)
    )


class BppPasswordResetConfirmView(PasswordResetConfirmView):
    """Weryfikuje link tokenem związanym z kontem (zamiast podpisu z pakietu).

    Zmiana hasła jest atomowa: POST blokuje wiersz użytkownika
    (``select_for_update``) i ponownie sprawdza token na świeżym odczycie.
    Dwa równoległe żądania z tym samym linkiem nie zmienią więc hasła dwa
    razy — drugie czeka na blokadę, a potem widzi już nowy hash hasła,
    od którego zależy token.
    """

    @method_decorator(never_cache)
    @method_decorator(sensitive_post_parameters())
    def dispatch(self, request, *args, **kwargs):
        self.uidb64 = args[0]
        if len(args) >= 3:
            # Link z maila: ``uid/timestamp/signature``.
            token_z_adresu = True
            self.token = f"{args[1]}-{args[2]}"
        else:
            # ``uid/ustaw-haslo/`` — token z sesji (patrz niżej).
            token_z_adresu = False
            zapis = request.session.get(KLUCZ_SESJI) or {}
            self.token = zapis.get("token", "") if zapis.get("uid") == args[0] else ""
        self.user = None
        self.validlink = False

        User = get_user_model()
        try:
            uid = force_str(urlsafe_base64_decode(self.uidb64))
            self.user = User.objects.get(pk=uid)
        except (ValueError, TypeError, OverflowError, User.DoesNotExist):
            self.user = None

        if link_wazny(self.user, self.token):
            self.validlink = True
            if token_z_adresu and request.method == "GET":
                # Jak ``django.contrib.auth``: token przenosimy do sesji
                # i przekierowujemy na adres bez tokenu. Formularz (POST),
                # nagłówek Referer i historia przeglądarki nie niosą już
                # tokenu; zostaje on tylko w pierwszym GET. Nowy klucz sesji:
                # uprawnienie do formularza nie trafia do identyfikatora
                # sesji, który istniał przed otwarciem linku.
                request.session.cycle_key()
                request.session[KLUCZ_SESJI] = {
                    "uid": self.uidb64,
                    "token": self.token,
                }
                return HttpResponseRedirect(
                    reverse("password_reset_confirm_ustaw", args=(self.uidb64,))
                )
        else:
            # Szablon nie może zdradzać, czyje konto kryje się pod ``uid``.
            self.user = None

        # Pomijamy ``dispatch`` z ``password_policies`` (stary podpis),
        # zostawiając resztę łańcucha (``LoggedOutMixin``, ``FormView``).
        return super(PasswordResetConfirmView, self).dispatch(request, *args, **kwargs)

    def _niewazny_link(self):
        self.validlink = False
        self.user = None
        return self.render_to_response(self.get_context_data())

    def post(self, request, *args, **kwargs):
        if not self.validlink:
            return self._niewazny_link()

        with transaction.atomic():
            zablokowany = (
                get_user_model()
                .objects.select_for_update()
                .filter(pk=self.user.pk)
                .first()
            )
            if not link_wazny(zablokowany, self.token):
                # Link został w międzyczasie użyty (albo konto zmienione).
                return self._niewazny_link()
            self.user = zablokowany
            form = self.get_form()
            if form.is_valid():
                return self.form_valid(form)
            return self.form_invalid(form)

    def form_valid(self, form):
        self.request.session.pop(KLUCZ_SESJI, None)
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        if not self.validlink:
            # Bez konta nie da się zbudować formularza (``form_class(None)``);
            # szablon i tak go nie pokazuje przy nieważnym linku.
            kwargs.setdefault("form", None)
        return super().get_context_data(**kwargs)
