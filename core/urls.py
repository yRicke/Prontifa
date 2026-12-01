from django.urls import path
from django.views.generic import RedirectView

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("entrar/", views.login_view, name="login"),
    path("sair/", views.logout_view, name="logout"),
    path("painel/", views.panel, name="panel"),
    # Funcionário: só o relógio. CEO: o mesmo relógio em modo espelho (?funcionario=<id>).
    path("relogio/", views.watch, name="watch"),
    path("app/", RedirectView.as_view(url="/relogio/")),
    path("watch/", RedirectView.as_view(url="/relogio/")),
    path("api/state/", views.state),
    path("api/employees/", views.employees),
    path("api/employees/<int:employee_id>/code/", views.employee_set_code),
    path("api/missions/", views.mission_create),
    path("api/missions/delegate/", views.mission_delegate),
    path("api/missions/<uuid:mission_id>/events/", views.mission_events),
    path("api/missions/<uuid:mission_id>/<str:action>/", views.mission_action),
    path("api/trainings/", views.training_create),
    path("api/trainings/generate/", views.training_generate),
    path("api/trainings/<uuid:training_id>/answer/", views.training_answer),
    path("api/trainings/<uuid:training_id>/delete/", views.training_delete),
    path("api/recordings/", views.recording_create),
    path("api/recordings/<uuid:recording_id>/audio/", views.recording_audio),
    path("api/recordings/<uuid:recording_id>/delete/", views.recording_delete),
    path("api/transcription/session/", views.transcription_session),
    path("api/knowledge/", views.knowledge_documents),
    path("api/knowledge/<uuid:document_id>/pdf/", views.knowledge_pdf),
    path("api/reports/", views.reports),
    path("api/voice/", views.voice),
    path("api/voice/<int:log_id>/feedback/", views.voice_feedback),
    path("api/catalog/", views.catalog),
    path("api/catalog/<str:sku>/delete/", views.catalog_delete),
    path("api/export.csv", views.export_csv),
]
