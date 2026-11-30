from django.urls import path
from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("watch/", views.watch, name="watch"),
    path("api/manager/", views.manager),
    path("api/watch/<str:code>/", views.device),
    path("api/watch/<str:code>/chat/", views.chat),
]
