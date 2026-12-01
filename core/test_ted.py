from django.test import Client

from .models import VoiceLog
from .tests import Base


class TedTests(Base):
    def test_ted_is_available_from_employee_watch_and_ceo_panel(self):
        employee = self.client_for("vendedor.teste")
        ceo = self.client_for("ceo.tijolao")

        watch = employee.get("/relogio/")
        self.assertContains(watch, 'id="ted-chat"')
        self.assertContains(watch, "Perfil operacional")
        self.assertNotContains(watch, 'id="chat-input"')
        self.assertContains(ceo.get("/painel/"), 'href="/relogio/ted/"')
        self.assertContains(ceo.get("/relogio/ted/"), "Perfil estratégico")
        self.assertNotContains(ceo.get("/relogio/?funcionario=" + str(self.uid("vendedor.teste"))), 'id="ted-chat"')
        self.assertRedirects(employee.get("/relogio/ted/"), "/relogio/", fetch_redirect_response=False)

    def test_operational_ted_uses_only_assigned_work_even_if_profile_is_spoofed(self):
        ceo = self.client_for("ceo.tijolao")
        self.create(ceo, title="Repor gôndola")
        self.create(ceo, key="other", assignee="bruna.tijolao", title="Fechar caixa")
        employee = self.client_for("vendedor.teste")

        result = self.post(employee, "/api/ted/", {
            "transcript": "Quais são minhas tarefas?", "profile": "strategic", "employee_id": self.uid("bruna.tijolao"),
        }).json()
        self.assertEqual(result["profile"], "operational")
        self.assertIn("Repor gôndola", result["reply"])
        self.assertNotIn("Fechar caixa", result["reply"])
        log = VoiceLog.objects.get(pk=result["log_id"])
        self.assertEqual(log.channel, "voice")
        self.assertEqual(log.user_id, self.uid("vendedor.teste"))

    def test_strategic_ted_summarizes_only_the_authenticated_company(self):
        ceo = self.client_for("ceo.tijolao")
        other_ceo = self.client_for("ceo.goldko")
        self.create(ceo, title="Repor gôndola")
        self.create(ceo, key="another", assignee="bruna.tijolao", title="Fechar caixa")
        self.create(other_ceo, assignee="vendedor.goldko", title="Rever loja")

        result = self.post(ceo, "/api/ted/", {
            "transcript": "Como está a empresa?", "tenant": "goldko",
        }).json()
        self.assertEqual(result["profile"], "strategic")
        self.assertIn("2 aguardando resposta", result["reply"])
        self.assertIn("3 funcionários ativos", result["reply"])
        self.assertNotIn("Repor gôndola", result["reply"])

    def test_ted_requires_an_authenticated_session_and_valid_transcript(self):
        self.assertEqual(self.post(Client(), "/api/ted/", {"transcript": "Oi"}).status_code, 401)
        self.assertRedirects(Client().get("/relogio/ted/"), "/entrar/", fetch_redirect_response=False)
        employee = self.client_for("vendedor.teste")
        self.assertEqual(self.post(employee, "/api/ted/", {"text": "Oi"}).status_code, 400)
        self.assertEqual(self.post(employee, "/api/ted/", {"transcript": " "}).status_code, 400)
