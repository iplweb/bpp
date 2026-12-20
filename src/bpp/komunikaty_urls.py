"""Adresy powiadomień — te same nazwy co w ``messages_extends.urls``, widoki
tylko dla POST (``bpp.views.komunikaty``)."""

from django.urls import path, re_path

from bpp.views.komunikaty import message_mark_all_read, message_mark_read

app_name = "messages_extends"

urlpatterns = [
    re_path(
        r"^mark_read/(?P<message_id>\d+)/$",
        message_mark_read,
        name="message_mark_read",
    ),
    path("mark_read/all/", message_mark_all_read, name="message_mark_all_read"),
]
