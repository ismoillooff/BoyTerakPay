from django.urls import path

from apps.users.views_internal import BotLinkContactView, BotSessionView, BotStartView

urlpatterns = [
    path("start/", BotStartView.as_view(), name="bot-start"),
    path("session/", BotSessionView.as_view(), name="bot-session"),
    path("link-contact/", BotLinkContactView.as_view(), name="bot-link-contact"),
]
