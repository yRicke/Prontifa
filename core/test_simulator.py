from unittest.mock import patch
from uuid import uuid4

from django.test import Client, override_settings

from .models import Membership, Recording
from .tests import Base
from .watch_session import SIMULATOR_PATHS


def resolve_test_knowledge(member):
    return f"base:{member.tenant.slug}" if member.tenant.slug == "tijolao" else None


def section_url(member):
    return "/registros/transcricoes/"


def save_transcript(member, *, transcript, duration_s, knowledge_base):
    assert knowledge_base == f"base:{member.tenant.slug}"
    return str(Recording.objects.create(
        tenant=member.tenant, user=member.user, transcript=transcript, duration_s=duration_s,
    ).pk)


class SimulatorTests(Base):
    def linked(self, path, username="vendedor.teste"):
        member = Membership.objects.get(user__username=username)
        client = Client()
        form = client.get(path, {"empresa": member.tenant.slug, "modo": "existente"})
        response = client.post(path, {"action": "existing", "code": member.employee_code,
                                      "attempt": form.context["attempt"]})
        self.assertRedirects(response, path, fetch_redirect_response=False)
        return client

    def test_only_cards_exist_for_tasks_and_learning_in_both_simulators(self):
        ceo = self.client_for("ceo.tijolao")
        mission = self.create(ceo, title="Atividade restrita").json()["mission"]
        for path in SIMULATOR_PATHS.values():
            with self.subTest(path=path):
                client = self.linked(path)
                page = client.get(path)
                self.assertContains(page, '<button class="tile tile-locked" type="button" disabled', count=2)
                for label in ("Tarefas", "Aprender"):
                    self.assertContains(page, label)
                for screen in ("tasks", "task", "reject", "tests", "quiz"):
                    self.assertNotContains(page, f'data-screen="{screen}"')
                self.assertNotContains(page, 'id="ted-task"')
                self.assertNotContains(page, "<audio")
                state = client.get(path + "api/state/").json()
                self.assertNotIn("missions", state)
                self.assertNotIn("trainings", state)
                self.assertEqual(self.post(client, path + f"api/missions/{mission['id']}/accept/").status_code, 404)
                self.assertEqual(self.post(client, path + f"api/trainings/{uuid4()}/answer/").status_code, 404)
                turn = self.post(client, path + "api/ted/", {"transcript": "Quais são minhas tarefas?"}).json()
                self.assertNotIn("Atividade restrita", turn["reply"])
                self.assertNotIn("missions", turn)

    @override_settings(SIMULATOR_KNOWLEDGE_PROVIDER="", SIMULATOR_RECORDINGS_MODULE="")
    def test_record_requires_the_host_integrations(self):
        path = SIMULATOR_PATHS["simulador_generico"]
        client = self.linked(path)
        endpoint = path + "api/recordings/"
        self.assertEqual(client.get(endpoint).status_code, 503)
        self.assertEqual(self.post(client, endpoint, {
            "transcript": "Teste", "duration_s": 1, "confirmed": True,
        }).status_code, 503)
        self.assertFalse(Recording.objects.exists())

    @override_settings(SIMULATOR_KNOWLEDGE_PROVIDER="core.test_simulator.resolve_test_knowledge",
                       SIMULATOR_RECORDINGS_MODULE="core.test_simulator")
    def test_saves_only_reviewed_text_with_a_base_for_the_authenticated_company(self):
        path = SIMULATOR_PATHS["simulador_generico"]
        endpoint = path + "api/recordings/"
        client = self.linked(path)
        self.assertEqual(client.get(endpoint).json()["section_url"], "/registros/transcricoes/")
        other = self.linked(path, "vendedor.goldko")
        self.assertEqual(other.get(endpoint).status_code, 503)
        self.assertEqual(client.post(endpoint, {"audio": "dados", "transcript": "Teste"}).status_code, 415)
        self.assertEqual(self.post(client, endpoint, {
            "audio": "dados", "transcript": "Teste", "duration_s": 1, "confirmed": True,
        }).status_code, 400)
        self.assertEqual(self.post(client, endpoint, {"transcript": "   ", "confirmed": True}).status_code, 400)
        self.assertEqual(self.post(client, endpoint, {"transcript": "Teste", "confirmed": False}).status_code, 400)
        saved = self.post(client, endpoint, {
            "transcript": "  Estoque revisado. ", "duration_s": 12, "confirmed": True,
        })
        self.assertEqual(saved.status_code, 201)
        recording = Recording.objects.get(pk=saved.json()["id"])
        self.assertEqual(recording.transcript, "Estoque revisado.")
        self.assertEqual(recording.duration_s, 12)
        self.assertEqual(recording.user.username, "vendedor.teste")
        self.assertFalse(recording.audio)
        with patch("core.test_simulator.save_transcript", return_value=None):
            unconfirmed = self.post(client, endpoint, {
                "transcript": "Sem retorno do módulo.", "duration_s": 5, "confirmed": True,
            })
        self.assertEqual(unconfirmed.status_code, 503)
