from io import BytesIO
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, override_settings

from .models import Membership, VoiceLog
from .tests import Base


def manual_pdf():
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=200)
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({
        NameObject("/F1"): DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                            NameObject("/Subtype"): NameObject("/Type1"),
                                            NameObject("/BaseFont"): NameObject("/Helvetica")}),
    })})
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 20 40 Td (Argamassa: conferir a etiqueta) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    data = BytesIO()
    writer.write(data)
    return data.getvalue()


class OperationsTests(Base):
    def setUp(self):
        super().setUp()
        self.ceo = self.client_for("ceo.tijolao")
        self.seller = self.client_for("bruna.tijolao")
        self.other_ceo = self.client_for("ceo.goldko")
        self.media = TemporaryDirectory()
        self.addCleanup(self.media.cleanup)
        self.enterContext(override_settings(MEDIA_ROOT=self.media.name))

    def upload(self, client, content, name="manual.pdf"):
        return client.post("/api/knowledge/", {"pdf": SimpleUploadedFile(name, content, "application/pdf")})

    def test_knowledge_accepts_pdf_and_protects_download(self):
        pdf = manual_pdf()
        self.assertEqual(self.upload(self.seller, pdf).status_code, 403)
        self.assertEqual(self.upload(self.ceo, b"texto comum").status_code, 400)
        response = self.upload(self.ceo, pdf)
        self.assertEqual(response.status_code, 201)
        document = response.json()["document"]
        self.assertTrue(document["has_text"])
        url = f"/api/knowledge/{document['id']}/pdf/"
        self.assertEqual(self.other_ceo.get(url).status_code, 404)
        self.assertEqual(self.other_ceo.get("/api/knowledge/").json()["documents"], [])
        download = self.ceo.get(url)
        self.assertEqual(b"".join(download.streaming_content), pdf)
        download.close()

    def test_report_persists_team_totals_and_isolates_companies(self):
        self.create(self.ceo, assignee="bruna.tijolao")
        self.assertEqual(self.post(self.seller, "/api/reports/").status_code, 403)
        response = self.post(self.ceo, "/api/reports/")
        self.assertEqual(response.status_code, 201)
        report = response.json()["report"]
        self.assertEqual(report["metrics"]["by_status"]["sent"], 1)
        entries = self.ceo.get("/api/reports/").json()["reports"]
        self.assertEqual(entries[0]["id"], report["id"])
        self.assertEqual(self.other_ceo.get("/api/reports/").json()["reports"], [])

    @patch("core.ai.generate_json")
    def test_voice_delegation_checks_recipient_and_is_idempotent(self, generate):
        url = "/api/missions/delegate/"
        data = {"text": "Bruna tem que conferir a argamassa", "idempotency_key": "audio01"}
        self.assertEqual(self.post(self.seller, url, data).status_code, 403)
        generate.return_value = {"employee": "vendedora goldko", "title": "Conferir argamassa", "description": "", "due_at": ""}
        self.assertEqual(self.post(self.ceo, url, data).status_code, 400)
        generate.return_value["employee"] = "Bruna"
        response = self.post(self.ceo, url, data)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.post(self.ceo, url, data).json()["mission"]["id"], response.json()["mission"]["id"])
        missions = self.seller.get("/api/state/").json()["missions"]
        self.assertEqual(len(missions), 1)
        self.assertEqual(missions[0]["title"], "Conferir argamassa")
        self.assertEqual(VoiceLog.objects.filter(intent="delegate_mission").count(), 1)

    @patch("core.ai.generate_json")
    def test_voice_rejects_a_shared_first_name(self, generate):
        self.User.objects.create_user("bruna.segunda", password="irrelevant")
        tenant = Membership.objects.get(user__username="bruna.tijolao").tenant
        Membership.objects.create(tenant=tenant, role=Membership.SELLER, display_name="Bruna Silva",
                                  user_id=self.uid("bruna.segunda"))
        generate.return_value = {"employee": "Bruna", "title": "Conferir argamassa", "description": "", "due_at": ""}
        response = self.post(self.ceo, "/api/missions/delegate/", {
            "text": "Bruna tem que conferir a argamassa", "idempotency_key": "audio02",
        })
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.seller.get("/api/state/").json()["missions"], [])

    @patch("core.ai.generate_json")
    def test_voice_rejects_multiple_registered_recipients(self, generate):
        generate.return_value = {"employee": "Bruna", "title": "Conferir argamassa", "description": "", "due_at": ""}
        response = self.post(self.ceo, "/api/missions/delegate/", {
            "text": "Bruna e Caio precisam conferir a argamassa", "idempotency_key": "audio03",
        })
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.seller.get("/api/state/").json()["missions"], [])

    @patch("core.ai.generate_json")
    def test_training_uses_employee_tasks_report_and_pdf_and_delivers_quiz(self, generate):
        self.create(self.ceo, assignee="bruna.tijolao")
        self.create(self.ceo, key="k2", assignee="caio.tijolao", title="Tarefa particular do Caio")
        self.post(self.ceo, "/api/reports/")
        self.upload(self.ceo, manual_pdf())
        self.upload(self.other_ceo, manual_pdf(), "privado.pdf")
        generate.side_effect = [
            {"employee": "Bruna"},
            {"title": "Conferência de argamassa", "instructions": "Confira a etiqueta antes da exposição.",
             "questions": [{"prompt": "O que conferir?", "options": ["Etiqueta", "Cor da parede"], "correct": 0}]},
        ]
        command = {"text": "Bruna tem que melhorar a conferência de argamassa", "source": "voice",
                   "idempotency_key": "treino01"}
        response = self.post(self.ceo, "/api/trainings/generate/", command)
        self.assertEqual(response.status_code, 201)
        context = generate.call_args.args[1]
        self.assertEqual(context["demandas"][0]["titulo"], "Conferir exposição de argamassa")
        self.assertEqual(context["relatorio"]["metricas"]["by_status"]["sent"], 1)
        self.assertEqual(context["base_de_conhecimento"][0]["documento"], "manual.pdf")
        self.assertNotIn("privado.pdf", str(context))
        self.assertNotIn("Tarefa particular do Caio", str(context))
        training_id = response.json()["training"]["id"]
        self.assertEqual(self.post(self.ceo, "/api/trainings/generate/", command).json()["training"]["id"], training_id)
        self.assertEqual(generate.call_count, 2)
        trainings = self.seller.get("/api/state/").json()["trainings"]
        training = next(t for t in trainings if t["id"] == training_id)
        self.assertEqual(training["instructions"], "Confira a etiqueta antes da exposição.")
        self.assertNotIn("correct", training["questions"][0])

    @patch("core.ai.generate_json")
    def test_training_can_find_an_employee_named_in_a_typed_instruction(self, generate):
        generate.side_effect = [
            {"employee": "Bruna"},
            {"title": "Conferência", "instructions": "Confira a etiqueta antes de guardar o produto.",
             "questions": [{"prompt": "O que conferir?", "options": ["Etiqueta", "Prateleira"], "correct": 0}]},
        ]
        response = self.post(self.ceo, "/api/trainings/generate/", {
            "text": "Bruna precisa melhorar a conferência de etiquetas", "idempotency_key": "treino-digitado",
        })
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["training"]["assignee_id"], self.uid("bruna.tijolao"))

    @override_settings(GEMINI_API_KEY="")
    def test_unconfigured_live_voice_returns_clear_error(self):
        self.assertEqual(self.post(Client(), "/api/transcription/session/").status_code, 401)
        self.assertEqual(self.post(self.seller, "/api/transcription/session/").status_code, 503)

    @patch("core.ai._post", return_value={"name": "auth_tokens/teste"})
    def test_command_transcription_uses_a_single_manual_turn(self, provider):
        response = self.post(self.ceo, "/api/transcription/session/", {"manual_turn": True})
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])
        payload = provider.call_args.args[1]
        self.assertEqual(payload["uses"], 1)
        self.assertEqual(payload["bidiGenerateContentSetup"], response.json()["setup"])
        config = response.json()["setup"]["realtimeInputConfig"]
        self.assertTrue(config["automaticActivityDetection"]["disabled"])
