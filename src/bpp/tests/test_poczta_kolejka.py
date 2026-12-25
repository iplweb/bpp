"""Maile przez kolejkę Celery, jak na produkcji: od nadania do wysłania."""

import json

import pytest
from django.core import mail
from django.core.mail import EmailMessage, EmailMultiAlternatives

from bpp import poczta


@pytest.fixture
def kolejka(settings, monkeypatch):
    """Zadanie wykonane od razu, ale argumenty przechodzą przez JSON."""
    settings.EMAIL_BACKEND = poczta.KOLEJKA_POCZTY
    from djcelery_email import tasks

    settings.CELERY_EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    # Wartości domyślne biblioteki; w teście nie przetrwałyby fikstury ``settings``.
    settings.CELERY_EMAIL_CHUNK_SIZE = 10
    settings.CELERY_EMAIL_MESSAGE_EXTRA_ATTRIBUTES = None

    def delay(*args):
        return tasks.send_emails(*json.loads(json.dumps(args)))

    monkeypatch.setattr(tasks.send_emails, "delay", delay)


def test_mail_z_html_zalacznikami_i_naglowkami(kolejka):
    wiadomosc = EmailMultiAlternatives(
        "Zażółć",
        "treść",
        "od@example.org",
        ["do@example.org"],
        bcc=["ukryty@example.org"],
        cc=["kopia@example.org"],
        reply_to=["odp@example.org"],
        headers={"X-Test": "1"},
        attachments=[("a.txt", "żółć", "text/plain"), ("b.bin", b"\xff\x00", None)],
    )
    wiadomosc.attach_alternative("<b>treść</b>", "text/html")
    wiadomosc.send()

    (wyslana,) = mail.outbox
    for pole in ("subject", "body", "from_email", "to", "cc", "bcc", "reply_to"):
        assert getattr(wyslana, pole) == getattr(wiadomosc, pole)
    assert wyslana.extra_headers == {"X-Test": "1"}
    assert [tuple(a) for a in wyslana.alternatives] == [("<b>treść</b>", "text/html")]
    assert [a[1] for a in wyslana.attachments] == ["żółć", b"\xff\x00"]
    assert "multipart/mixed" in wyslana.message().as_string()


def test_mail_w_samym_html(kolejka):
    wiadomosc = EmailMessage("t", "<b>x</b>", "od@example.org", ["do@example.org"])
    wiadomosc.content_subtype = "html"
    wiadomosc.send()
    assert mail.outbox[0].message().get_content_type() == "text/html"


@pytest.mark.django_db
def test_potwierdzenie_zgloszenia_i_mail_do_administratorow(
    kolejka, settings, uczelnia
):
    from model_bakery import baker

    from zglos_publikacje.models import Zgloszenie_Publikacji
    from zglos_publikacje.powiadomienia import wyslij_potwierdzenie_odbioru

    settings.ADMINS = [("Admin", "admin@example.org")]
    zgloszenie = baker.make(Zgloszenie_Publikacji, email="autor@example.org")
    assert wyslij_potwierdzenie_odbioru(zgloszenie, "example.org")
    poczta.mail_admins_uczelni(uczelnia, "temat", "treść")
    assert [m.to for m in mail.outbox] == [["autor@example.org"], ["admin@example.org"]]
