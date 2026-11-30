import json
from unittest.mock import patch
from django.test import TestCase, Client
from .models import Employee, Demand, Recording, Training

class WorkflowTests(TestCase):
    def post(self,url,data):
        return self.client.post(url,data=json.dumps(data),content_type="application/json")

    def pair(self,name="Ronaldo",code="AXB123"):
        response=self.post("/api/manager/",{"action":"pair","name":name,"role":"Operações","code":code})
        self.assertEqual(response.status_code,201)
        return Employee.objects.get(code=code)

    def test_pages_and_pairing(self):
        self.assertContains(self.client.get("/"),"Prontifa")
        self.assertContains(self.client.get("/watch/"),"AXB123")
        self.assertIsNone(self.client.get("/api/watch/AXB123/").json()["employee"])
        self.pair()
        self.assertEqual(self.client.get("/api/watch/AXB123/").json()["employee"]["name"],"Ronaldo")
        self.assertEqual(self.post("/api/manager/",{"action":"pair","name":"Outro","code":"AXB123"}).status_code,409)

    def test_demands_and_device_scope(self):
        e=self.pair()
        other=self.pair("Ana","XYZ789")
        response=self.post("/api/manager/",{"action":"demand","employee_id":e.id,"title":"Conferir estoque","instructions":"Contar itens","due_date":"2026-12-01"})
        self.assertEqual(response.status_code,201)
        d=Demand.objects.get(employee=e)
        self.assertEqual(self.client.get("/api/watch/XYZ789/").json()["demands"],[])
        self.assertEqual(self.post("/api/watch/XYZ789/",{"action":"status","id":d.id,"status":"done"}).status_code,404)
        self.assertEqual(self.post("/api/watch/AXB123/",{"action":"status","id":d.id,"status":"done"}).status_code,200)
        d.refresh_from_db()
        self.assertEqual(d.status,"done")

    def test_quiz_scoring_and_no_answer_leak(self):
        e=self.pair()
        payload={"action":"training","employee_id":e.id,"title":"Segurança","questions":[{"prompt":"Usar EPI?","options":["Sim","Não"],"correct":0},{"prompt":"Informar falhas?","options":["Sim","Não"],"correct":0}]}
        self.assertEqual(self.post("/api/manager/",payload).status_code,201)
        t=Training.objects.get(employee=e)
        data=self.client.get("/api/watch/AXB123/").json()
        self.assertNotIn("correct",data["trainings"][0]["questions"][0])
        self.assertEqual(self.post("/api/watch/AXB123/",{"action":"quiz","id":t.id,"answers":[0]}).status_code,400)
        self.assertEqual(self.post("/api/watch/AXB123/",{"action":"quiz","id":t.id,"answers":[0,1]}).status_code,200)
        t.refresh_from_db()
        self.assertEqual(t.score,50)
        self.assertEqual(self.post("/api/watch/AXB123/",{"action":"quiz","id":t.id,"answers":[0,0]}).status_code,409)

    def test_record_approval_mask_and_delete(self):
        self.pair()
        data={"action":"record","transcript":"Falha no estoque. teste@example.com CPF 123.456.789-00"}
        self.assertEqual(self.post("/api/watch/AXB123/",data).status_code,400)
        self.assertEqual(Recording.objects.count(),0)
        self.assertEqual(self.post("/api/watch/AXB123/",{**data,"approved":True}).status_code,200)
        r=Recording.objects.get()
        self.assertNotIn("teste@example.com",r.transcript)
        self.assertNotIn("123.456.789-00",r.transcript)
        self.assertEqual(self.post("/api/manager/",{"action":"delete_recording","id":r.id}).status_code,201)
        self.assertEqual(Recording.objects.count(),0)

    @patch.dict("os.environ",{"OPENAI_API_KEY":""})
    def test_contextual_demo_chat(self):
        self.pair()
        self.post("/api/manager/",{"action":"knowledge","title":"Trocas","content":"Prazo interno: 7 dias."})
        response=self.post("/api/watch/AXB123/chat/",{"question":"Qual o prazo de trocas?"})
        self.assertEqual(response.status_code,200)
        self.assertIn("7 dias",response.json()["reply"])
        self.assertEqual(response.json()["mode"],"demo")

    def test_csrf_required(self):
        client=Client(enforce_csrf_checks=True)
        self.assertEqual(client.post("/api/manager/",data="{}",content_type="application/json").status_code,403)
        client.get("/")
        token=client.cookies["csrftoken"].value
        response=client.post("/api/manager/",data=json.dumps({"action":"pair","name":"Ronaldo","code":"AXB123"}),content_type="application/json",HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code,201)
