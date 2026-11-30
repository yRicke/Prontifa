import json
import re
from datetime import date
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods
from rest_framework import serializers
from .models import Employee, Demand, Knowledge, Training, Recording
from .services import assistant_reply

@ensure_csrf_cookie
def dashboard(request):
    return render(request, "dashboard.html")

@ensure_csrf_cookie
def watch(request):
    return render(request, "watch.html")

def error(message, status=400):
    return JsonResponse({"error":str(message)}, status=status)

def body(request):
    try:
        data = json.loads(request.body)
        if not isinstance(data, dict):
            raise ValueError()
        return data
    except (ValueError, UnicodeDecodeError):
        raise ValueError("JSON inválido.")

def string(data, field, limit=10000, required=True):
    value = data.get(field, "")
    if not isinstance(value, str) or (required and not value.strip()) or len(value) > limit:
        raise ValueError("Campo inválido: " + field)
    return value.strip()

def employee_data(e):
    return {"id":e.id,"name":e.name,"role":e.role,"code":e.code}

def demand_data(d):
    return {"id":d.id,"employee_id":d.employee_id,"title":d.title,"instructions":d.instructions,"due_date":str(d.due_date or ""),"status":d.status}

def training_data(t, manager=False):
    questions = t.questions if manager else [{"prompt":q["prompt"],"options":q["options"]} for q in t.questions]
    return {"id":t.id,"employee_id":t.employee_id,"title":t.title,"questions":questions,"score":t.score,"completed":t.completed_at is not None}

def recording_data(r):
    return {"id":r.id,"employee_id":r.employee_id,"transcript":r.transcript,"created_at":r.created_at.isoformat()}

class PairSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    role = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    code = serializers.RegexField(r"^[A-Z0-9]{6}$")

def manager_state():
    employees = [employee_data(e) for e in Employee.objects.order_by("name")]
    demands = [demand_data(d) for d in Demand.objects.order_by("-id")]
    trainings = [training_data(t, True) for t in Training.objects.order_by("-id")]
    recordings = [recording_data(r) for r in Recording.objects.order_by("-id")]
    knowledge = list(Knowledge.objects.order_by("-id").values("id","title","content"))
    return {"employees":employees,"demands":demands,"trainings":trainings,"recordings":recordings,"knowledge":knowledge}

def validate_questions(questions):
    if not isinstance(questions,list) or not 1 <= len(questions) <= 20:
        raise ValueError("Inclua de 1 a 20 perguntas.")
    clean=[]
    for q in questions:
        if not isinstance(q,dict):
            raise ValueError("Pergunta inválida.")
        prompt=string(q,"prompt",240)
        options=q.get("options")
        correct=q.get("correct")
        if not isinstance(options,list) or not 2 <= len(options) <= 4 or any(not isinstance(o,str) or not o.strip() or len(o)>150 for o in options):
            raise ValueError("Cada pergunta precisa de 2 a 4 alternativas.")
        if type(correct) is not int or not 0 <= correct < len(options):
            raise ValueError("Marque uma alternativa correta.")
        clean.append({"prompt":prompt,"options":[o.strip() for o in options],"correct":correct})
    return clean

@require_http_methods(["GET","POST"])
def manager(request):
    # Local demo only: no production authentication.
    if request.method == "GET":
        return JsonResponse(manager_state())
    try:
        data=body(request)
        action=data.get("action")
        if action=="pair":
            s=PairSerializer(data={**data,"code":string(data,"code",12).upper()})
            if not s.is_valid():
                return error(s.errors)
            Employee.objects.create(**s.validated_data)
        elif action=="knowledge":
            Knowledge.objects.create(title=string(data,"title",180),content=string(data,"content",8000))
        elif action in ("demand","training"):
            e=Employee.objects.get(pk=data.get("employee_id"))
            title=string(data,"title",180)
            if action=="demand":
                due=string(data,"due_date",10,False)
                Demand.objects.create(employee=e,title=title,instructions=string(data,"instructions",5000),due_date=date.fromisoformat(due) if due else None)
            else:
                Training.objects.create(employee=e,title=title,questions=validate_questions(data.get("questions")))
        elif action=="delete_recording":
            Recording.objects.filter(pk=data.get("id")).delete()
        else:
            return error("Operação desconhecida.")
        return JsonResponse(manager_state(),status=201)
    except Employee.DoesNotExist:
        return error("Funcionário não encontrado.",404)
    except IntegrityError:
        return error("Código já vinculado.",409)
    except (ValueError, TypeError) as exc:
        return error(exc)

def device_state(e):
    return {"employee":employee_data(e),"demands":[demand_data(d) for d in e.demands.order_by("-id")],"trainings":[training_data(t) for t in e.trainings.order_by("-id")]}

@require_http_methods(["GET","POST"])
def device(request,code):
    e=Employee.objects.filter(code=code.upper()).first()
    if not e:
        return JsonResponse({"employee":None,"demands":[],"trainings":[]}) if request.method=="GET" else error("Relógio não vinculado.",404)
    if request.method=="GET":
        return JsonResponse(device_state(e))
    try:
        data=body(request)
        action=data.get("action")
        if action=="status":
            d=e.demands.get(pk=data.get("id"))
            status=data.get("status")
            if status not in ("pending","doing","done"):
                return error("Status inválido.")
            d.status=status
            d.save(update_fields=["status"])
        elif action=="quiz":
            with transaction.atomic():
                t=e.trainings.get(pk=data.get("id"))
                if t.completed_at:
                    return error("Treinamento já respondido.",409)
                answers=data.get("answers")
                if not isinstance(answers,list) or len(answers)!=len(t.questions) or any(type(a) is not int or not 0<=a<len(q["options"]) for a,q in zip(answers,t.questions)):
                    return error("Responda a todas as perguntas.")
                t.answers=answers
                t.score=round(100*sum(a==q["correct"] for a,q in zip(answers,t.questions))/len(t.questions))
                t.completed_at=timezone.now()
                t.save(update_fields=["answers","score","completed_at"])
        elif action=="record":
            if data.get("approved") is not True:
                return error("Confirme a revisão e autorização antes de enviar.")
            transcript=string(data,"transcript",6000)
            # Basic masking is not legal compliance or a professional-content classifier.
            transcript=re.sub(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b","[e-mail removido]",transcript)
            transcript=re.sub(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b","[CPF removido]",transcript)
            Recording.objects.create(employee=e,transcript=transcript)
        else:
            return error("Operação desconhecida.")
        return JsonResponse(device_state(e))
    except (Demand.DoesNotExist,Training.DoesNotExist):
        return error("Item não encontrado neste relógio.",404)
    except (ValueError,TypeError) as exc:
        return error(exc)

@require_http_methods(["POST"])
def chat(request,code):
    e=Employee.objects.filter(code=code.upper()).first()
    if not e:
        return error("Relógio não vinculado.",404)
    try:
        question=string(body(request),"question",1000)
        return JsonResponse(assistant_reply(question,e,Knowledge.objects.values("title","content"),e.demands.values("title","instructions","status"),e.trainings.values("title")))
    except ValueError as exc:
        return error(exc)
