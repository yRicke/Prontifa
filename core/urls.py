from django.urls import include, path
from django.views.generic import RedirectView

from . import views
from .watch_session import SIMULATOR_PATHS

watch_api = [
    path("state/", views.state),
    path("missions/<uuid:mission_id>/events/", views.mission_events),
    path("missions/<uuid:mission_id>/<str:action>/", views.mission_action),
    path("trainings/<uuid:training_id>/answer/", views.training_answer),
    path("recordings/", views.recording_create),
    path("transcription/session/", views.transcription_session),
    path("ted/", views.ted_voice),
    path("voice/", views.voice),
    path("voice/<int:log_id>/feedback/", views.voice_feedback),
]

simulator_api = [
    path("state/", views.state),
    path("recordings/", views.simulator_recordings),
    path("ted/", views.ted_voice),
    path("voice/<int:log_id>/feedback/", views.voice_feedback),
]

def simulator_urls(name, mount):
    prefix = mount.lstrip("/")
    return [
        path(prefix, views.watch, name=name),
        path(prefix + "vinculacao/", views.watch_pairing_status, name=f"{name}_pairing_status"),
        path(prefix + "sair/", views.logout_view, name=f"{name}_logout"),
        path(prefix + "api/", include(simulator_api)),
    ]


urlpatterns = [
    path("", views.home, name="home"),
    path("entrar/", views.login_view, name="login"),
    path("sair/", views.logout_view, name="logout"),
    path("painel/", views.panel, name="panel"),
    # Funcionário: só o relógio. CEO: o mesmo relógio em modo espelho (?funcionario=<id>).
    path("relogio/", views.watch, name="watch"),
    path("relogio/ted/", views.strategic_ted, name="strategic_ted"),
    path("relogio/vinculacao/", views.watch_pairing_status, name="watch_pairing_status"),
    path("relogio/simulador/", RedirectView.as_view(pattern_name="simulador_smartwatch", query_string=True)),
    *simulator_urls("simulador_smartwatch", SIMULATOR_PATHS["simulador_smartwatch"]),
    *simulator_urls("simulador_generico", SIMULATOR_PATHS["simulador_generico"]),
    path("app/", RedirectView.as_view(url="/relogio/")),
    path("watch/", RedirectView.as_view(url="/relogio/")),
    path("api/", include(watch_api)),
    path("api/employees/", views.employees),
    path("api/employees/<int:employee_id>/code/", views.employee_set_code),
    path("api/missions/", views.mission_create),
    path("api/missions/delegate/", views.mission_delegate),
    path("api/trainings/", views.training_create),
    path("api/trainings/generate/", views.training_generate),
    path("api/trainings/<uuid:training_id>/delete/", views.training_delete),
    path("api/recordings/<uuid:recording_id>/audio/", views.recording_audio),
    path("api/recordings/<uuid:recording_id>/delete/", views.recording_delete),
    path("api/knowledge/", views.knowledge_documents),
    path("api/knowledge/<uuid:document_id>/pdf/", views.knowledge_pdf),
    path("api/reports/", views.reports),
    path("api/catalog/", views.catalog),
    path("api/catalog/<str:sku>/delete/", views.catalog_delete),
    path("api/export.csv", views.export_csv),
]
