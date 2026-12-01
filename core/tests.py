"""Testes dos critérios de aceite da Fase 1 (Manual de Campo, seções 04, 06 e 12)."""
import json
from datetime import datetime
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from .models import Membership, Mission, MissionEvent, SecurityEvent, Tenant, Training, VoiceLog
from .seed import DEMO_PASSWORD, seed
from .services import parse_draft

NO_AI = patch.dict("os.environ", {"OPENAI_API_KEY": ""})


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()
        User = get_user_model()
        employees = [
            ("tijolao", "vendedor.teste", "Vendedor de Teste", "VEN1001"),
            ("tijolao", "bruna.tijolao", "Bruna (fictícia)", "BRU1001"),
            ("tijolao", "caio.tijolao", "Caio (fictício)", "CAI1001"),
            ("goldko", "vendedor.goldko", "Vendedora GoldKo Teste", "GLD1001"),
            ("agro", "vendedor.agro", "Vendedor Agro Teste", "AGR1001"),
        ]
        for company, username, name, code in employees:
            tenant = Tenant.objects.get(slug=company)
            user = User.objects.create_user(username=username)
            Membership.objects.create(tenant=tenant, user=user, role=Membership.SELLER, display_name=name, employee_code=code)
            if company == "tijolao":
                Training.objects.create(tenant=tenant, assignee=user, creator=User.objects.get(username="ceo.tijolao"),
                                        title="Exposição de argamassas (exemplo)", questions=[
                                            {"prompt": "Qual argamassa é indicada para porcelanato?", "options": ["AC-I", "AC-III"], "correct": 1},
                                            {"prompt": "Onde consultar o estoque?", "options": ["No catálogo", "No sistema da loja"], "correct": 1},
                                            {"prompt": "Ao recusar uma tarefa, o que fazer?", "options": ["Recusar apenas", "Dizer o motivo"], "correct": 1},
                                        ])

    def setUp(self):
        self.User = get_user_model()

    def client_for(self, username):
        c = Client()
        member = Membership.objects.select_related("tenant").get(user__username=username)
        if member.role == Membership.MANAGER:
            self.assertTrue(c.login(username=username, password=DEMO_PASSWORD))
        else:
            form = c.get("/relogio/", {"empresa": member.tenant.slug, "modo": "existente"})
            response = c.post("/relogio/", {"action": "existing", "code": member.employee_code, "attempt": form.context["attempt"]})
            self.assertRedirects(response, "/relogio/", fetch_redirect_response=False)
        return c

    def post(self, client, url, data=None):
        return client.post(url, data=json.dumps(data or {}), content_type="application/json")

    def uid(self, username):
        return self.User.objects.get(username=username).id

    def create(self, client, key="k1", assignee="vendedor.teste", title="Conferir exposição de argamassa"):
        return self.post(client, "/api/missions/", {"idempotency_key": key, "title": title, "assignee_id": self.uid(assignee),
                                                    "due_at": "2026-12-01T10:00", "source": "voice"})


class AccessTests(Base):
    def test_pages_require_login_and_route_by_role(self):
        self.assertRedirects(Client().get("/"), "/entrar/", fetch_redirect_response=False)
        self.assertEqual(Client().get("/api/state/").status_code, 401)
        gestor, vendedor = self.client_for("ceo.tijolao"), self.client_for("vendedor.teste")
        self.assertRedirects(gestor.get("/"), "/painel/", fetch_redirect_response=False)
        # Funcionário só tem o relógio.
        self.assertRedirects(vendedor.get("/"), "/relogio/", fetch_redirect_response=False)
        self.assertContains(gestor.get("/painel/"), "Nova tarefa")
        page = vendedor.get("/relogio/")
        for fn in ("Tarefas", "Conversar", "Teste", "Gravar"):
            self.assertContains(page, fn)
        self.assertRedirects(vendedor.get("/painel/"), "/relogio/", fetch_redirect_response=False)
        self.assertRedirects(vendedor.get("/app/"), "/relogio/", fetch_redirect_response=False)

    def test_ceo_opens_watch_mirror_read_only(self):
        ceo = self.client_for("ceo.tijolao")
        page = ceo.get(f"/relogio/?funcionario={self.uid('bruna.tijolao')}")
        self.assertContains(page, "somente leitura")
        self.assertContains(page, "Bruna (fictícia)")
        self.create(ceo, assignee="bruna.tijolao")
        mirror = ceo.get(f"/api/state/?as={self.uid('bruna.tijolao')}").json()
        self.assertEqual(mirror["mirror"]["name"], "Bruna (fictícia)")
        self.assertEqual(len(mirror["missions"]), 1)
        self.assertNotIn("correct", mirror["trainings"][0]["questions"][0])
        # Não espelha funcionário de outra empresa; funcionário não usa espelho.
        self.assertEqual(ceo.get(f"/api/state/?as={self.uid('vendedor.goldko')}").status_code, 404)
        own = self.client_for("vendedor.teste").get(f"/api/state/?as={self.uid('bruna.tijolao')}").json()
        self.assertNotIn("mirror", own)
        self.assertEqual(own["missions"], [])

    def test_login_page_and_wrong_password(self):
        self.assertContains(Client().get("/entrar/"), "Prontidão para o")
        response = Client().post("/entrar/", {"username": "ceo.tijolao", "password": "errada"})
        self.assertContains(response, "inválidos")

    @override_settings(DEBUG=True)
    def test_login_explains_missing_demo_accounts(self):
        Membership.objects.all().delete()
        self.assertContains(Client().get("/entrar/"), "manage.py seed_demo")

    def test_demo_login_form_routes_ceo_to_panel(self):
        client = Client(enforce_csrf_checks=True)
        client.get("/entrar/")
        response = client.post("/entrar/", {
            "username": "ceo.tijolao", "password": DEMO_PASSWORD,
            "csrfmiddlewaretoken": client.cookies["csrftoken"].value,
        }, follow=True)
        self.assertRedirects(response, "/painel/")

    def test_seller_cannot_create_or_verify(self):
        vendedor = self.client_for("vendedor.teste")
        self.assertEqual(self.create(vendedor).status_code, 403)
        self.assertEqual(Mission.objects.count(), 0)
        self.assertEqual(self.client_for("vendedor.teste").get("/api/export.csv").status_code, 403)
        self.assertGreaterEqual(SecurityEvent.objects.count(), 2)

    def test_tenant_isolation(self):
        gestor = self.client_for("ceo.tijolao")
        mission_id = self.create(gestor).json()["mission"]["id"]
        outro = self.client_for("ceo.goldko")
        self.assertEqual(outro.get("/api/state/").json()["missions"], [])
        self.assertEqual(self.post(outro, f"/api/missions/{mission_id}/cancel/").status_code, 404)
        self.assertEqual(outro.get(f"/api/missions/{mission_id}/events/").status_code, 404)
        # Gestor não atribui missão a vendedor de outra empresa.
        response = self.post(gestor, "/api/missions/", {"idempotency_key": "x", "title": "T", "assignee_id": self.uid("vendedor.goldko")})
        self.assertEqual(response.status_code, 400)
        # Catálogo também é isolado.
        skus = {i["sku"] for i in outro.get("/api/catalog/").json()["items"]}
        self.assertNotIn("ARG-AC3-20", skus)

    def test_seller_sees_only_own_missions(self):
        gestor = self.client_for("ceo.tijolao")
        mission_id = self.create(gestor, assignee="bruna.tijolao").json()["mission"]["id"]
        vendedor = self.client_for("vendedor.teste")
        self.assertEqual(vendedor.get("/api/state/").json()["missions"], [])
        self.assertEqual(self.post(vendedor, f"/api/missions/{mission_id}/accept/").status_code, 404)
        self.assertNotIn("metrics", vendedor.get("/api/state/").json())

    def test_csrf_required(self):
        c = Client(enforce_csrf_checks=True)
        c.login(username="ceo.tijolao", password=DEMO_PASSWORD)
        self.assertEqual(c.post("/api/missions/", data="{}", content_type="application/json").status_code, 403)

    def test_stale_csrf_token_after_login_in_other_tab(self):
        c = Client(enforce_csrf_checks=True)
        c.get("/entrar/")
        old_token = c.cookies["csrftoken"].value
        c.post("/entrar/", {"username": "ceo.tijolao", "password": DEMO_PASSWORD, "csrfmiddlewaretoken": old_token})
        # Login em "outra aba" troca o token; a aba antiga ainda tem o velho no formulário de sair.
        c.get("/entrar/")
        stale = old_token
        response = c.post("/sair/", {"csrfmiddlewaretoken": stale})
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "Sua sessão mudou", status_code=403)
        api = c.post("/api/missions/", data="{}", content_type="application/json", HTTP_X_CSRFTOKEN=stale)
        self.assertIn("sessão mudou", api.json()["error"])
        # Com o token atual (o que o navegador agora lê do cookie), sair funciona.
        self.assertRedirects(c.post("/sair/", {"csrfmiddlewaretoken": c.cookies["csrftoken"].value}), "/entrar/",
                             fetch_redirect_response=False)


class MissionFlowTests(Base):
    def test_full_cycle_persists_status_and_times(self):
        gestor, vendedor = self.client_for("ceo.tijolao"), self.client_for("vendedor.teste")
        response = self.create(gestor)
        self.assertEqual(response.status_code, 201)
        mid = response.json()["mission"]["id"]
        self.assertEqual(vendedor.get("/api/state/").json()["missions"][0]["status"], "sent")
        # Fora de ordem: não conclui antes de confirmar; gestor não verifica antes da conclusão.
        self.assertEqual(self.post(vendedor, f"/api/missions/{mid}/complete/").status_code, 409)
        self.assertEqual(self.post(gestor, f"/api/missions/{mid}/verify/").status_code, 409)
        self.assertEqual(self.post(vendedor, f"/api/missions/{mid}/accept/").status_code, 200)
        self.assertEqual(self.post(vendedor, f"/api/missions/{mid}/complete/").status_code, 200)
        self.assertEqual(self.post(gestor, f"/api/missions/{mid}/verify/").status_code, 200)
        m = Mission.objects.get(pk=mid)
        self.assertEqual(m.status, "completed")
        self.assertTrue(m.accepted_at and m.completed_at and m.verified_at)
        self.assertLessEqual(m.created_at, m.accepted_at)
        self.assertEqual(list(m.events.values_list("type", flat=True)),
                         ["mission_created", "assigned", "accepted", "completed", "verified"])
        self.assertTrue(all(e.tenant_id == m.tenant_id for e in MissionEvent.objects.all()))
        state = gestor.get("/api/state/").json()
        self.assertEqual(state["metrics"]["completion_rate"], 100)
        self.assertIsNotNone(state["metrics"]["median_send_to_accept_s"])

    def test_no_duplicate_mission_on_retry(self):
        gestor = self.client_for("ceo.tijolao")
        first = self.create(gestor, key="retry-1")
        second = self.create(gestor, key="retry-1")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertTrue(second.json()["duplicate"])
        self.assertEqual(Mission.objects.count(), 1)

    def test_repeated_accept_is_idempotent(self):
        gestor, vendedor = self.client_for("ceo.tijolao"), self.client_for("vendedor.teste")
        mid = self.create(gestor).json()["mission"]["id"]
        self.post(vendedor, f"/api/missions/{mid}/accept/")
        again = self.post(vendedor, f"/api/missions/{mid}/accept/")
        self.assertEqual(again.status_code, 200)
        self.assertTrue(again.json()["duplicate"])
        self.assertEqual(MissionEvent.objects.filter(type="accepted").count(), 1)

    def test_cancel_hides_from_seller(self):
        gestor, vendedor = self.client_for("ceo.tijolao"), self.client_for("vendedor.teste")
        mid = self.create(gestor).json()["mission"]["id"]
        self.assertEqual(self.post(gestor, f"/api/missions/{mid}/cancel/").status_code, 200)
        self.assertEqual(vendedor.get("/api/state/").json()["missions"], [])
        self.assertEqual(self.post(vendedor, f"/api/missions/{mid}/accept/").status_code, 409)

    def test_export_csv(self):
        gestor = self.client_for("ceo.tijolao")
        self.create(gestor)
        response = gestor.get("/api/export.csv")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Conferir exposição de argamassa", response.content.decode("utf-8"))


class VoiceAndCatalogTests(Base):
    SELLERS = [{"id": 1, "name": "Vendedor de Teste"}, {"id": 2, "name": "Bruna (fictícia)"}]

    def test_demo_sentence_from_field_script(self):
        now = timezone.make_aware(datetime(2026, 12, 4, 8, 0))
        draft = parse_draft("Peça ao vendedor de teste para conferir a exposição de argamassa até as 10h", self.SELLERS, now)
        self.assertEqual(draft["title"], "Conferir a exposição de argamassa")
        self.assertEqual(draft["assignee_id"], 1)
        self.assertEqual(timezone.localtime(datetime.fromisoformat(draft["due_at"])).hour, 10)
        self.assertEqual(draft["warnings"], [])

    def test_draft_without_assignee_asks_human(self):
        draft = parse_draft("Conferir o estoque de tijolos amanhã até 9h", self.SELLERS)
        self.assertIsNone(draft["assignee_id"])
        self.assertTrue(draft["warnings"])

    @NO_AI
    def test_manager_voice_returns_draft_and_never_creates_mission(self):
        gestor = self.client_for("ceo.tijolao")
        res = self.post(gestor, "/api/voice/", {"text": "Fala pra Bruna organizar a vitrine até 17h", "channel": "voice"}).json()
        self.assertEqual(res["intent"], "create_draft")
        self.assertEqual(res["draft"]["assignee_id"], self.uid("bruna.tijolao"))
        self.assertEqual(Mission.objects.count(), 0)  # humano precisa confirmar

    @NO_AI
    def test_seller_commands_and_feedback_metric(self):
        gestor, vendedor = self.client_for("ceo.tijolao"), self.client_for("vendedor.teste")
        mid = self.create(gestor).json()["mission"]["id"]
        res = self.post(vendedor, "/api/voice/", {"text": "Quais são minhas missões?"}).json()
        self.assertEqual(res["intent"], "get_my_missions")
        self.assertIn("argamassa", res["reply"])
        res = self.post(vendedor, "/api/voice/", {"text": "confirmar missão", "channel": "voice"}).json()
        self.assertEqual((res["suggested_action"], res["mission_id"]), ("accept", mid))
        self.assertEqual(Mission.objects.get(pk=mid).status, "sent")  # voz sugere, toque confirma
        self.assertEqual(self.post(vendedor, f"/api/voice/{res['log_id']}/feedback/", {"correct": True}).status_code, 200)
        other = self.post(vendedor, "/api/voice/", {"text": "xyz"}).json()
        self.post(vendedor, f"/api/voice/{other['log_id']}/feedback/", {"correct": False})
        self.assertEqual(gestor.get("/api/state/").json()["metrics"]["voice_accuracy"], 50)
        # Não avalia registro de outra pessoa.
        self.assertEqual(self.post(gestor, f"/api/voice/{res['log_id']}/feedback/", {"correct": False}).status_code, 404)

    @NO_AI
    def test_catalog_cites_source_and_does_not_invent(self):
        vendedor = self.client_for("vendedor.teste")
        res = self.post(vendedor, "/api/voice/", {"text": "Quanto custa a argamassa AC-III?"}).json()
        self.assertEqual(res["item"]["sku"], "ARG-AC3-20")
        self.assertIn("Fonte: Catálogo fictício", res["reply"])
        self.assertIn("R$ 52,90", res["reply"])
        self.assertIn("Estoque: consulte o sistema da loja", res["reply"])
        no_price = self.post(vendedor, "/api/voice/", {"text": "rejunte flexível"}).json()
        self.assertIn("não consta na fonte", no_price["reply"])
        missing = self.post(vendedor, "/api/voice/", {"text": "tem telha colonial?"}).json()
        self.assertFalse(missing["found"])
        self.assertIn("Não encontrei", missing["reply"])

    @NO_AI
    def test_technical_question_is_escalated(self):
        agro = self.client_for("vendedor.agro")
        res = self.post(agro, "/api/voice/", {"text": "Qual a dosagem do fertilizante NPK por hectare?"}).json()
        self.assertEqual(res["intent"], "escalate")
        self.assertIn("agrônomo", res["reply"])
        self.assertEqual(VoiceLog.objects.get(pk=res["log_id"]).intent, "escalate")


@override_settings(MEDIA_ROOT=__import__("tempfile").mkdtemp(prefix="prontifa-test-media-"))
class WatchFunctionTests(Base):
    """As 4 funções do relógio: tarefas (aceitar/recusar com motivo), teste, gravação e conversa (produtos do CEO)."""

    def test_reject_requires_reason_and_reaches_ceo(self):
        ceo, func = self.client_for("ceo.tijolao"), self.client_for("vendedor.teste")
        mid = self.create(ceo).json()["mission"]["id"]
        self.assertEqual(self.post(func, f"/api/missions/{mid}/reject/", {"reason": ""}).status_code, 400)
        self.assertEqual(self.post(func, f"/api/missions/{mid}/reject/", {"reason": "Falta material"}).status_code, 200)
        m = Mission.objects.get(pk=mid)
        self.assertEqual((m.status, m.reject_reason), ("rejected", "Falta material"))
        self.assertIsNotNone(m.rejected_at)
        self.assertEqual(self.post(func, f"/api/missions/{mid}/accept/").status_code, 409)
        board = ceo.get("/api/state/").json()
        self.assertEqual(board["missions"][0]["reject_reason"], "Falta material")
        self.assertEqual(board["metrics"]["by_status"]["rejected"], 1)
        events = ceo.get(f"/api/missions/{mid}/events/").json()["events"]
        self.assertEqual(events[-1]["reason"], "Falta material")
        # CEO não recusa pelo funcionário.
        mid2 = self.create(ceo, key="k2").json()["mission"]["id"]
        self.assertEqual(self.post(ceo, f"/api/missions/{mid2}/reject/", {"reason": "x x x"}).status_code, 403)

    def test_training_created_by_ceo_answered_once_on_watch(self):
        ceo, func = self.client_for("ceo.tijolao"), self.client_for("vendedor.teste")
        questions = [{"prompt": "Usar EPI?", "options": ["Sim", "Não"], "correct": 0},
                     {"prompt": "Informar falhas?", "options": ["Sim", "Não", "Às vezes"], "correct": 0}]
        self.assertEqual(self.post(func, "/api/trainings/", {"title": "T", "assignee_id": "all", "questions": questions}).status_code, 403)
        self.assertEqual(self.post(ceo, "/api/trainings/", {"title": "Segurança", "assignee_id": self.uid("vendedor.teste"),
                                                           "questions": questions}).status_code, 201)
        self.assertEqual(self.post(ceo, "/api/trainings/", {"title": "Ruim", "assignee_id": "all",
                                                           "questions": [{"prompt": "?", "options": ["só uma"], "correct": 0}]}).status_code, 400)
        mine = [t for t in func.get("/api/state/").json()["trainings"] if t["title"] == "Segurança"][0]
        self.assertNotIn("correct", mine["questions"][0])
        self.assertEqual(self.post(func, f"/api/trainings/{mine['id']}/answer/", {"answers": [0]}).status_code, 400)
        res = self.post(func, f"/api/trainings/{mine['id']}/answer/", {"answers": [0, 1]}).json()
        self.assertEqual((res["score"], res["right"]), (50, 1))
        self.assertEqual(self.post(func, f"/api/trainings/{mine['id']}/answer/", {"answers": [0, 0]}).status_code, 409)
        # Outro funcionário não responde teste alheio.
        self.assertEqual(self.post(self.client_for("bruna.tijolao"), f"/api/trainings/{mine['id']}/answer/",
                                   {"answers": [0, 0]}).status_code, 404)
        self.assertIsNotNone(ceo.get("/api/state/").json()["metrics"]["tests_avg"])

    def test_recording_upload_review_and_access(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        func, ceo = self.client_for("vendedor.teste"), self.client_for("ceo.tijolao")
        audio = lambda: SimpleUploadedFile("g.webm", b"\x1aE\xdf\xa3fake-webm", content_type="audio/webm")
        self.assertEqual(func.post("/api/recordings/", {"audio": audio(), "transcript": "oi"}).status_code, 400)  # sem confirmação
        bad = SimpleUploadedFile("x.txt", b"nada", content_type="text/plain")
        self.assertEqual(func.post("/api/recordings/", {"audio": bad, "confirmed": "true"}).status_code, 400)
        res = func.post("/api/recordings/", {"audio": audio(), "transcript": "Faltou argamassa AC-III", "duration_s": "12", "confirmed": "true"})
        self.assertEqual(res.status_code, 201)
        rid = res.json()["recording"]["id"]
        self.assertEqual(ceo.get("/api/state/").json()["recordings"][0]["transcript"], "Faltou argamassa AC-III")
        played = ceo.get(f"/api/recordings/{rid}/audio/")
        self.assertEqual(played.status_code, 200)
        self.assertEqual(b"".join(played.streaming_content)[:4], b"\x1aE\xdf\xa3")
        played.close()
        self.assertEqual(self.client_for("bruna.tijolao").get(f"/api/recordings/{rid}/audio/").status_code, 404)
        self.assertEqual(self.client_for("ceo.goldko").get(f"/api/recordings/{rid}/audio/").status_code, 404)
        self.assertEqual(self.post(func, f"/api/recordings/{rid}/delete/").status_code, 403)
        self.assertEqual(self.post(ceo, f"/api/recordings/{rid}/delete/").status_code, 200)
        self.assertEqual(ceo.get("/api/state/").json()["recordings"], [])
        # CEO não grava pelo funcionário.
        self.assertEqual(ceo.post("/api/recordings/", {"transcript": "x", "confirmed": "true"}).status_code, 403)

    @NO_AI
    def test_ceo_launches_product_and_watch_agent_finds_it(self):
        ceo, func = self.client_for("ceo.tijolao"), self.client_for("vendedor.teste")
        product = {"sku": "tel-col-1", "name": "Telha colonial vermelha", "description": "Telha cerâmica colonial.", "price": "3,49", "unit": "un"}
        self.assertEqual(self.post(func, "/api/catalog/", product).status_code, 403)
        self.assertEqual(self.post(ceo, "/api/catalog/", product).status_code, 201)
        self.assertEqual(self.post(ceo, "/api/catalog/", product).status_code, 409)
        res = self.post(func, "/api/voice/", {"text": "tem telha colonial?"}).json()
        self.assertIn("TEL-COL-1", res["reply"])
        self.assertIn("R$ 3,49", res["reply"])
        self.assertIn("Cadastro do CEO", res["reply"])
        self.assertEqual(self.post(ceo, "/api/catalog/TEL-COL-1/delete/").status_code, 200)
        self.assertIn("Não encontrei", self.post(func, "/api/voice/", {"text": "tem telha colonial?"}).json()["reply"])

    @NO_AI
    def test_agent_lists_pending_tests(self):
        res = self.post(self.client_for("vendedor.teste"), "/api/voice/", {"text": "tenho algum teste?"}).json()
        self.assertEqual(res["intent"], "get_my_tests")
        self.assertIn("Exposição de argamassas", res["reply"])
