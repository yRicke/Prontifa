import csv
import json
import os
from datetime import datetime
from functools import wraps
from urllib.parse import urlencode
from uuid import uuid4

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.db import IntegrityError, transaction
from django.http import FileResponse, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from . import ai, enrollment, operations, ted
from .models import (CatalogItem, KnowledgeDocument, Membership, Mission, MissionEvent, Recording, Report,
                     SecurityEvent, Training, VoiceLog)
from .seed import DEMO_CEO_USERNAMES, DEMO_PASSWORD
from .services import catalog_data, create_draft, manager_intent, metrics, validate_questions
from .simulator_recordings import RecordingUnavailable, recording_destination
from .watch_session import SIMULATOR_PATHS

CEO = Membership.MANAGER
EMPLOYEE = Membership.SELLER


# --------------------------------------------------------------------------- utilidades

class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def membership_of(user):
    if not user.is_authenticated:
        return None
    return Membership.objects.select_related("tenant").filter(user=user).first()


def deny(request, action, detail=""):
    m = membership_of(request.user)
    SecurityEvent.objects.create(tenant=m.tenant if m else None, user=request.user if request.user.is_authenticated else None,
                                 action=action, detail=detail[:240])


def api(roles=None):
    """Exige sessão autenticada com vínculo a uma empresa e, se informado, um dos perfis."""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            m = membership_of(request.user)
            if not m or (request.simulator_route and m.role != EMPLOYEE):
                return JsonResponse({"error": "Faça login."}, status=401)
            if roles and m.role not in roles:
                deny(request, "role_denied", f"{view.__name__} por {m.role}")
                return JsonResponse({"error": "Seu perfil não permite esta ação."}, status=403)
            request.member = m
            request.tenant = m.tenant
            try:
                return view(request, *args, **kwargs)
            except (ApiError, ai.ProviderError) as exc:
                return JsonResponse({"error": str(exc)}, status=exc.status)

        return wrapper

    return decorator


def body(request):
    try:
        data = json.loads(request.body or b"{}")
    except (ValueError, UnicodeDecodeError):
        raise ApiError("JSON inválido.")
    if not isinstance(data, dict):
        raise ApiError("JSON inválido.")
    return data


def text_field(data, field, limit, required=True):
    value = data.get(field, "")
    if value is None:
        value = ""
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise ApiError("Campo inválido: " + field)
    return value.strip()


def iso(dt):
    return timezone.localtime(dt).isoformat() if dt else None


def mission_data(m):
    return {
        "id": str(m.id), "title": m.title, "description": m.description, "status": m.status,
        "status_label": m.get_status_display(), "assignee_id": m.assignee_id,
        "assignee_name": m.assignee.membership.display_name, "creator_name": m.creator.membership.display_name,
        "due_at": iso(m.due_at), "source": m.source, "created_at": iso(m.created_at), "accepted_at": iso(m.accepted_at),
        "rejected_at": iso(m.rejected_at), "reject_reason": m.reject_reason, "completed_at": iso(m.completed_at),
        "verified_at": iso(m.verified_at), "cancelled_at": iso(m.cancelled_at),
    }


def training_data(t, for_ceo=False):
    questions = t.questions if for_ceo else [{"prompt": q["prompt"], "options": q["options"]} for q in t.questions]
    data = {"id": str(t.id), "title": t.title, "assignee_id": t.assignee_id, "assignee_name": t.assignee.membership.display_name,
            "questions": questions, "instructions": t.instructions, "score": t.score,
            "completed_at": iso(t.completed_at), "created_at": iso(t.created_at)}
    if for_ceo:
        data["answers"] = t.answers
    return data


def recording_data(r):
    return {"id": str(r.id), "user": r.user.membership.display_name, "user_id": r.user_id, "duration_s": r.duration_s,
            "transcript": r.transcript, "has_audio": bool(r.audio), "created_at": iso(r.created_at)}


def employee_members(tenant):
    return tenant.members.filter(role=EMPLOYEE, user__is_active=True).order_by("display_name", "user_id")


def employees_of(tenant):
    return [{"id": m.user_id, "name": m.display_name}
            for m in employee_members(tenant)]


def missions_qs(request):
    qs = Mission.objects.filter(tenant=request.tenant).select_related("assignee__membership", "creator__membership")
    if request.member.role == EMPLOYEE:
        qs = qs.filter(assignee=request.user)
    return qs


def get_mission(request, mission_id):
    """Busca escopada por empresa (e por responsável, para funcionário). Fora do escopo = 404."""
    mission = missions_qs(request).filter(pk=mission_id).first()
    if not mission:
        deny(request, "mission_not_in_scope", str(mission_id))
        raise ApiError("Tarefa não encontrada.", 404)
    return mission


def record(mission, type_, actor, **payload):
    MissionEvent.objects.create(tenant=mission.tenant, mission=mission, type=type_, actor=actor, payload=payload)


def employee_view(tenant, user):
    """O que aparece no relógio de um funcionário (usado por ele mesmo e pelo espelho do CEO)."""
    missions = (Mission.objects.filter(tenant=tenant, assignee=user).exclude(status=Mission.CANCELLED)
                .select_related("assignee__membership", "creator__membership"))
    trainings = Training.objects.filter(tenant=tenant, assignee=user).select_related("assignee__membership")
    return {"missions": [mission_data(x) for x in missions], "trainings": [training_data(t) for t in trainings]}


# --------------------------------------------------------------------------- páginas

@never_cache
def login_view(request):
    if membership_of(request.user):
        return redirect("home")
    error = None
    if request.method == "POST":
        user = authenticate(request, username=request.POST.get("username", "").strip(), password=request.POST.get("password", ""))
        member = membership_of(user) if user else None
        if member and member.role == CEO:
            login(request, user)
            return redirect("home")
        error = "Usuário ou senha inválidos."
    return login_page(request, error)


def login_page(request, error, status=200):
    demo = demo_accounts()
    return render(request, "login.html", {
        "error": error, "demo": demo, "demo_password": DEMO_PASSWORD if demo else "",
        "demo_setup_required": settings.DEBUG and not demo,
    }, status=status)


def csrf_failure(request, reason=""):
    """Falha de CSRF (normalmente token velho após login em outra aba): resposta amigável, sem executar a ação."""
    simulator_api = SIMULATOR_PATHS.get(request.simulator_route, "/") + "api/"
    if request.path_info.startswith(("/api/", simulator_api)):
        return JsonResponse({"error": "Sua sessão mudou (login em outra aba). Recarregue a página."}, status=403)
    if request.path == reverse(watch_route(request)):
        return watch_pairing_stale(request, status=403)
    return login_page(request, "Sua sessão mudou, provavelmente por um login em outra aba. Entre novamente.", status=403)


def demo_accounts():
    if not settings.DEBUG:
        return []
    members = Membership.objects.filter(role=CEO, user__is_active=True, user__username__in=DEMO_CEO_USERNAMES)
    return [{"username": m.user.username, "name": m.display_name, "role": m.get_role_display(), "tenant": m.tenant.name}
            for m in sorted(members.select_related("user", "tenant"),
                            key=lambda m: (m.tenant.slug != "tijolao", m.tenant.name, m.display_name))]


def watch_url(company, route="watch", fresh=False):
    params = {"novo": "1"} if fresh else {}
    if company:
        params["empresa"] = company
    return f"{reverse(route)}?{urlencode(params)}" if params else reverse(route)


def watch_route(request):
    return request.simulator_route or "watch"


@require_POST
def logout_view(request):
    member = membership_of(request.user)
    logout(request)
    if member and member.role == EMPLOYEE:
        return redirect(watch_url(member.tenant.slug, watch_route(request)))
    if request.simulator_route:
        return redirect(request.simulator_route)
    return redirect("login")


def home(request):
    m = membership_of(request.user)
    if not m:
        return redirect("login")
    return redirect("panel" if m.role == CEO else "watch")


@never_cache
@ensure_csrf_cookie
def panel(request):
    m = membership_of(request.user)
    if not m:
        return redirect("login")
    if m.role != CEO:
        return redirect("watch")
    return render(request, "panel.html", {
        "member": m, "live_transcription": bool(settings.GEMINI_API_KEY),
        "pairing_url": request.build_absolute_uri(watch_url(m.tenant.slug)),
        "smartwatch_url": watch_url(m.tenant.slug, "simulador_smartwatch", fresh=True),
        "generic_simulator_url": watch_url(m.tenant.slug, "simulador_generico", fresh=True),
    })


@never_cache
@ensure_csrf_cookie
@require_GET
def strategic_ted(request):
    member = membership_of(request.user)
    if not member:
        return redirect("login")
    if member.role != CEO:
        return redirect("watch")
    return render(request, "ted.html", {"member": member, "strategic": True})


@never_cache
@ensure_csrf_cookie
@require_http_methods(["GET", "POST"])
def watch(request):
    """O funcionário só tem o relógio. O CEO abre o mesmo relógio, em modo espelho, para qualquer funcionário."""
    route = watch_route(request)
    if request.simulator_route and request.method == "GET" and request.GET.get("novo") == "1":
        request.session.flush()
        return redirect(watch_url(request.GET.get("empresa", "")[:50], route))

    current = request.session.get("watch_attempt", {})
    if request.method == "POST" and current.get("id") != request.POST.get("attempt", ""):
        return watch_pairing_stale(request)
    if request.method == "GET" and "attempt" in request.GET and current.get("id") != request.GET["attempt"]:
        return watch_pairing_stale(request)

    m = membership_of(request.user)
    if not m or (request.simulator_route and m.role != EMPLOYEE):
        if request.method == "POST":
            return pair_watch(request, current)
        company = request.GET["empresa"].strip()[:50] if "empresa" in request.GET else None
        attempt = enrollment.watch_attempt(request, company=company)
        return watch_pairing_page(request, attempt, existing=request.GET.get("modo") == "existente")
    if request.method == "POST":
        return redirect(route)
    if m.role == EMPLOYEE:
        return render(request, "simulator.html" if request.simulator_route else "watch.html", {
            "member": m, "mirror": False, "live_transcription": bool(settings.GEMINI_API_KEY),
            "pairing_url": watch_url(m.tenant.slug, route),
            "watch_logout": reverse(f"{route}_logout" if request.simulator_route else "logout"),
            "api_prefix": reverse(route).rstrip("/") if request.simulator_route else "",
            "simulator": request.simulator_route,
        })
    employees = employees_of(m.tenant)
    try:
        selected = int(request.GET.get("funcionario") or (employees[0]["id"] if employees else 0))
    except ValueError:
        selected = 0
    return render(request, "watch.html", {"member": m, "mirror": True, "employees": employees, "selected": selected})


@never_cache
def watch_pairing_page(request, attempt, error=None, *, existing=False, status=200):
    route = watch_route(request)
    check_url = f"{reverse(f'{route}_pairing_status')}?{urlencode({'attempt': attempt['id']})}"
    return render(request, "watch_pairing.html", {
        "error": error, "existing": existing, "watch_action": reverse(route),
        "simulator": request.simulator_route,
        "check_url": check_url, "attempt": attempt["id"],
        "suggested_code": None if existing else attempt["code"],
    }, status=status)


@never_cache
def watch_pairing_stale(request, status=409):
    return render(request, "watch_pairing.html", {"stale": True, "simulator": request.simulator_route}, status=status)


@never_cache
@require_GET
def watch_pairing_status(request):
    attempt = request.session.get("watch_attempt", {})
    if attempt.get("id") != request.GET.get("attempt", ""):
        return JsonResponse({"expired": True, "ready": False})
    member = membership_of(request.user)
    if member and member.role == EMPLOYEE:
        return JsonResponse({"paired": True, "ready": False})
    if not attempt.get("code"):
        return JsonResponse({"expired": True, "ready": False})
    return JsonResponse({"ready": bool(enrollment.pairing_member(attempt["company"], attempt["code"]))})


def pair_watch(request, attempt):
    action = request.POST.get("action")
    if action == "regenerate":
        enrollment.watch_attempt(request, renew=True)
        return redirect(watch_route(request))

    if action == "suggested":
        code = attempt["code"]
    elif action == "existing":
        if enrollment.pairing_attempts_limited(request):
            return watch_pairing_page(request, attempt, "Muitas tentativas. Aguarde alguns minutos.", existing=True, status=429)
        try:
            code = enrollment.normalize_employee_code(request.POST.get("code", ""))
        except ValueError as exc:
            return watch_pairing_page(request, attempt, str(exc), existing=True, status=400)
    else:
        return watch_pairing_page(request, attempt, "Escolha um código para vincular.", status=400)

    member = enrollment.pairing_member(attempt["company"], code)
    if not member:
        if action == "existing":
            enrollment.record_failed_pairing(request)
            return watch_pairing_page(request, attempt, "Código não encontrado. Confira o código ou abra o link enviado pelo CEO.",
                                      existing=True, status=400)
        return watch_pairing_page(request, attempt, "Aguardando o cadastro do código no painel.", status=400)
    request.session["watch_attempt"] = {"id": attempt["id"], "company": attempt["company"]}
    login(request, member.user, backend="django.contrib.auth.backends.ModelBackend")
    return redirect(watch_route(request))


def registered_employee_data(member):
    return {"id": member.user_id, "name": member.display_name, "code": member.employee_code}


def read_employee_code(data):
    try:
        return enrollment.normalize_employee_code(text_field(data, "code", 16))
    except ValueError as exc:
        raise ApiError(str(exc)) from exc


@never_cache
@require_http_methods(["GET", "POST"])
@api(roles=[CEO])
def employees(request):
    if request.method == "GET":
        return JsonResponse({"employees": [registered_employee_data(m) for m in employee_members(request.tenant)]})
    data = body(request)
    name = text_field(data, "name", 120)
    code = read_employee_code(data)
    try:
        with transaction.atomic():
            user = get_user_model().objects.create_user(username=f"funcionario_{uuid4().hex}")
            member = Membership.objects.create(user=user, tenant=request.tenant, role=EMPLOYEE, display_name=name,
                                               employee_code=code)
    except IntegrityError as exc:
        if request.tenant.members.filter(employee_code=code).exists():
            raise ApiError("Esse código já está cadastrado para outro funcionário desta empresa.", 409) from exc
        raise
    return JsonResponse({"employee": registered_employee_data(member)}, status=201)


@never_cache
@require_POST
@api(roles=[CEO])
def employee_set_code(request, employee_id):
    member = employee_members(request.tenant).filter(user_id=employee_id).first()
    if not member:
        raise ApiError("Funcionário não encontrado.", 404)
    code = read_employee_code(body(request))
    try:
        updated = Membership.objects.filter(pk=member.pk, tenant=request.tenant, role=EMPLOYEE,
                                            employee_code__isnull=True).update(employee_code=code)
    except IntegrityError as exc:
        raise ApiError("Esse código já está cadastrado para outro funcionário desta empresa.", 409) from exc
    if not updated:
        raise ApiError("Este funcionário já possui um código cadastrado.", 409)
    member.employee_code = code
    return JsonResponse({"employee": registered_employee_data(member)})


# --------------------------------------------------------------------------- API: estado

@require_http_methods(["GET"])
@api()
def state(request):
    m = request.member
    base = {"me": {"id": request.user.id, "name": m.display_name, "role": m.role},
            "tenant": {"name": request.tenant.name, "segment": request.tenant.get_segment_display(), "city": request.tenant.city},
            "server_time": iso(timezone.now()), "ai_enabled": bool(os.getenv("OPENAI_API_KEY", "").strip())}

    if request.simulator_route:
        return JsonResponse({"me": base["me"]})

    if m.role == EMPLOYEE:
        return JsonResponse({**base, **employee_view(request.tenant, request.user)})

    if "as" in request.GET:  # Espelho do relógio: somente leitura, só funcionário da mesma empresa.
        target_id = request.GET["as"]
        target = None
        if target_id.isdecimal() and len(target_id) <= 19:
            target = employee_members(request.tenant).filter(user_id=target_id).select_related("user").first()
        if not target:
            deny(request, "mirror_not_in_scope", request.GET["as"])
            raise ApiError("Funcionário não encontrado.", 404)
        return JsonResponse({**base, "mirror": {"id": target.user_id, "name": target.display_name},
                             **employee_view(request.tenant, target.user)})

    missions = list(missions_qs(request))
    trainings = list(Training.objects.filter(tenant=request.tenant).select_related("assignee__membership"))
    voice = list(VoiceLog.objects.filter(tenant=request.tenant).select_related("user__membership").order_by("-created_at"))
    recordings = Recording.objects.filter(tenant=request.tenant).select_related("user__membership")
    return JsonResponse({
        **base,
        "missions": [mission_data(x) for x in missions],
        "employees": employees_of(request.tenant),
        "trainings": [training_data(t, for_ceo=True) for t in trainings],
        "recordings": [recording_data(r) for r in recordings],
        "metrics": metrics(missions, voice, SecurityEvent.objects.filter(tenant=request.tenant).count(), trainings),
        "voice_log": [{"id": v.id, "user": v.user.membership.display_name, "transcript": v.transcript, "intent": v.intent,
                       "reply": v.reply, "mode": v.mode, "correct": v.correct, "created_at": iso(v.created_at)} for v in voice[:40]],
    })


# --------------------------------------------------------------------------- API: tarefas (missões)

@require_POST
@api(roles=[CEO])
def mission_create(request):
    data = body(request)
    key = text_field(data, "idempotency_key", 64)
    return save_mission(request, data, key)


@require_POST
@api(roles=[CEO])
def mission_delegate(request):
    data = body(request)
    key = text_field(data, "idempotency_key", 64)
    existing = Mission.objects.filter(tenant=request.tenant, idempotency_key=key).first()
    if existing:
        return JsonResponse({"mission": mission_data(existing), "duplicate": True})
    command = text_field(data, "text", 1000)
    try:
        draft = operations.interpret_mission(request.tenant, command)
    except ValueError as exc:
        raise ApiError(str(exc)) from exc
    if not draft.get("title"):
        raise ApiError("Diga qual tarefa o funcionário deve realizar.")
    return save_mission(request, draft, key, log_delegation=True)


def save_mission(request, data, key, log_delegation=False):
    existing = Mission.objects.filter(tenant=request.tenant, idempotency_key=key).first()
    if existing:  # Reenvio seguro após falha de rede: devolve a mesma tarefa.
        return JsonResponse({"mission": mission_data(existing), "duplicate": True}, status=200)
    title = text_field(data, "title", 160)
    description = text_field(data, "description", 2000, required=False)
    assignee_id = data.get("assignee_id")
    assignee = None
    if type(assignee_id) in (int, str):
        try:
            assignee = Membership.objects.filter(tenant=request.tenant, role=EMPLOYEE, user_id=assignee_id,
                                                 user__is_active=True).first()
        except ValueError:
            pass
    if not assignee:
        deny(request, "assignee_not_in_tenant", str(data.get("assignee_id")))
        raise ApiError("Selecione um funcionário desta empresa.")
    due_at = None
    if data.get("due_at"):
        try:
            due_at = datetime.fromisoformat(text_field(data, "due_at", 40))
        except ValueError:
            raise ApiError("Prazo inválido.")
        if timezone.is_naive(due_at):
            due_at = timezone.make_aware(due_at)
    source = "voice" if data.get("source") == "voice" else "text"
    try:
        with transaction.atomic():
            mission = Mission.objects.create(
                tenant=request.tenant, creator=request.user, assignee=assignee.user, title=title, description=description,
                due_at=due_at, source=source, origin_text=text_field(data, "origin_text", 1000, required=False), idempotency_key=key,
            )
            record(mission, "mission_created", request.user, title=title, source=source)
            record(mission, "assigned", request.user, assignee_id=assignee.user_id)
            if log_delegation:
                VoiceLog.objects.create(tenant=request.tenant, user=request.user, channel="voice", mode="ai",
                                        transcript=mission.origin_text, intent="delegate_mission",
                                        reply=f"{title}. Tarefa enviada para {assignee.display_name}.")
    except IntegrityError:
        mission = Mission.objects.filter(tenant=request.tenant, idempotency_key=key).first()
        if not mission:
            raise
        return JsonResponse({"mission": mission_data(mission), "duplicate": True}, status=200)
    return JsonResponse({"mission": mission_data(mission), "duplicate": False}, status=201)


# ação -> (perfil, estados de origem, estado final, campo de horário, evento)
TRANSITIONS = {
    "accept": (EMPLOYEE, {Mission.SENT}, Mission.ACCEPTED, "accepted_at", "accepted"),
    "reject": (EMPLOYEE, {Mission.SENT}, Mission.REJECTED, "rejected_at", "rejected"),
    "complete": (EMPLOYEE, {Mission.ACCEPTED}, Mission.COMPLETED, "completed_at", "completed"),
    "verify": (CEO, {Mission.COMPLETED}, Mission.COMPLETED, "verified_at", "verified"),
    "cancel": (CEO, {Mission.SENT, Mission.ACCEPTED}, Mission.CANCELLED, "cancelled_at", "cancelled"),
}
VERBS = dict(accept="aceitar", reject="recusar", complete="concluir", verify="verificar", cancel="cancelar")


@require_POST
@api()
def mission_action(request, mission_id, action):
    if action not in TRANSITIONS:
        raise ApiError("Ação desconhecida.", 404)
    role, sources, target, stamp, event = TRANSITIONS[action]
    if request.member.role != role:
        deny(request, "role_denied", f"{action} por {request.member.role}")
        raise ApiError("Seu perfil não permite esta ação.", 403)
    reason = ""
    if action == "reject":
        reason = text_field(body(request), "reason", 500, required=False)
        if len(reason) < 3:
            raise ApiError("Diga o motivo da recusa.")
    with transaction.atomic():
        mission = get_mission(request, mission_id)
        mission = Mission.objects.select_for_update().get(pk=mission.pk)
        if getattr(mission, stamp):  # Repetição da mesma ação: idempotente, sem novo evento.
            return JsonResponse({"mission": mission_data(mission), "duplicate": True})
        if mission.status not in sources:
            raise ApiError(f"Não é possível {VERBS[action]} uma tarefa {mission.get_status_display().lower()}.", 409)
        mission.status = target
        setattr(mission, stamp, timezone.now())
        fields = ["status", stamp]
        if action == "reject":
            mission.reject_reason = reason
            fields.append("reject_reason")
        mission.save(update_fields=fields)
        record(mission, event, request.user, **({"reason": reason} if reason else {}))
    return JsonResponse({"mission": mission_data(mission), "duplicate": False})


@require_http_methods(["GET"])
@api()
def mission_events(request, mission_id):
    mission = get_mission(request, mission_id)
    return JsonResponse({"events": [{"type": e.type, "actor": e.actor.membership.display_name, "occurred_at": iso(e.occurred_at),
                                     "reason": e.payload.get("reason", "")}
                                    for e in mission.events.select_related("actor__membership")]})


# --------------------------------------------------------------------------- API: testes (questionários)

@require_POST
@api(roles=[CEO])
def training_create(request):
    data = body(request)
    title = text_field(data, "title", 160)
    try:
        questions = validate_questions(data.get("questions"))
    except ValueError as exc:
        raise ApiError(str(exc))
    target = data.get("assignee_id")
    members = Membership.objects.filter(tenant=request.tenant, role=EMPLOYEE).select_related("user")
    if target != "all":
        members = members.filter(user_id=target)
    members = list(members)
    if not members:
        deny(request, "training_assignee_not_in_tenant", str(target))
        raise ApiError("Selecione um funcionário desta empresa.")
    created = [Training.objects.create(tenant=request.tenant, creator=request.user, assignee=m.user, title=title, questions=questions)
               for m in members]
    return JsonResponse({"created": len(created)}, status=201)


@require_POST
@api(roles=[CEO])
def training_generate(request):
    data = body(request)
    key = text_field(data, "idempotency_key", 64)
    existing = Training.objects.filter(tenant=request.tenant, idempotency_key=key).first()
    if existing:
        return JsonResponse({"training": training_data(existing, for_ceo=True), "duplicate": True})
    text = text_field(data, "text", 3000)
    target = data.get("assignee_id")
    if target is None:
        try:
            member = operations.identify_employee(request.tenant, text)
        except ValueError as exc:
            raise ApiError(str(exc)) from exc
    else:
        if type(target) is not int or target <= 0:
            raise ApiError("Selecione um funcionário da empresa.")
        member = Membership.objects.filter(tenant=request.tenant, role=EMPLOYEE, user_id=target,
                                           user__is_active=True).first()
        if not member:
            raise ApiError("Selecione um funcionário da empresa.")
    context = operations.training_context(request.tenant, member, text)
    generated = operations.generate_training(context)
    try:
        title = text_field(generated, "title", 160)
        instructions = text_field(generated, "instructions", 4000)
        questions = validate_questions(generated.get("questions"))
    except (ApiError, ValueError) as exc:
        raise ApiError("O Gemini retornou um treinamento incompleto. Tente gerar novamente.", 502) from exc

    training, created = Training.objects.get_or_create(tenant=request.tenant, idempotency_key=key, defaults={
        "creator": request.user, "assignee_id": member.user_id, "title": title, "instructions": instructions,
        "questions": questions,
    })
    return JsonResponse({"training": training_data(training, for_ceo=True), "duplicate": not created},
                        status=201 if created else 200)


@never_cache
@require_POST
@api()
def transcription_session(request):
    return JsonResponse(ai.transcription_session(body(request).get("manual_turn") is True))


def knowledge_data(document):
    return {"id": str(document.id), "name": document.name, "has_text": bool(document.passages),
            "created_at": iso(document.created_at)}


@require_http_methods(["GET", "POST"])
@api(roles=[CEO])
def knowledge_documents(request):
    if request.method == "GET":
        documents = KnowledgeDocument.objects.filter(tenant=request.tenant)
        return JsonResponse({"documents": [knowledge_data(doc) for doc in documents.iterator()]})
    file = request.FILES.get("pdf")
    if file is None or not file.name.lower().endswith(".pdf"):
        raise ApiError("Selecione um arquivo PDF.")
    try:
        passages = operations.extract_pdf(file)
    except ValueError as exc:
        raise ApiError(str(exc)) from exc
    document = KnowledgeDocument(tenant=request.tenant, uploader=request.user, name=file.name[:160], passages=passages)
    document.pdf.save(file.name, file, save=False)
    try:
        document.save()
    except Exception:
        document.pdf.delete(save=False)
        raise
    return JsonResponse({"document": knowledge_data(document)}, status=201)


@never_cache
@require_http_methods(["GET"])
@api(roles=[CEO])
def knowledge_pdf(request, document_id):
    document = KnowledgeDocument.objects.filter(tenant=request.tenant, pk=document_id).first()
    if not document:
        raise ApiError("PDF não encontrado.", 404)
    try:
        stream = document.pdf.open("rb")
    except FileNotFoundError as exc:
        raise ApiError("PDF indisponível.", 404) from exc
    return FileResponse(stream, as_attachment=True, filename=document.name, content_type="application/pdf")


def report_data(report):
    return {"id": str(report.id), "period_start": iso(report.period_start), "period_end": iso(report.period_end),
            **report.snapshot}


@require_http_methods(["GET", "POST"])
@api(roles=[CEO])
def reports(request):
    if request.method == "GET":
        return JsonResponse({"reports": [report_data(report) for report in Report.objects.filter(tenant=request.tenant)[:20]]})
    return JsonResponse({"report": report_data(operations.generate_report(request.tenant, request.user))}, status=201)


@require_POST
@api(roles=[EMPLOYEE])
def training_answer(request, training_id):
    with transaction.atomic():
        t = Training.objects.select_for_update().filter(pk=training_id, tenant=request.tenant, assignee=request.user).first()
        if not t:
            deny(request, "training_not_in_scope", str(training_id))
            raise ApiError("Teste não encontrado.", 404)
        if t.completed_at:
            raise ApiError("Este teste já foi respondido.", 409)
        answers = body(request).get("answers")
        if (not isinstance(answers, list) or len(answers) != len(t.questions)
                or any(type(a) is not int or not 0 <= a < len(q["options"]) for a, q in zip(answers, t.questions))):
            raise ApiError("Responda todas as perguntas.")
        right = sum(a == q["correct"] for a, q in zip(answers, t.questions))
        t.answers = answers
        t.score = round(100 * right / len(t.questions))
        t.completed_at = timezone.now()
        t.save(update_fields=["answers", "score", "completed_at"])
    # Depois de responder, o funcionário pode ver o gabarito para aprender.
    review = [{"prompt": q["prompt"], "chosen": a, "correct": q["correct"], "options": q["options"]} for a, q in zip(answers, t.questions)]
    return JsonResponse({"score": t.score, "right": right, "total": len(t.questions), "review": review})


@require_POST
@api(roles=[CEO])
def training_delete(request, training_id):
    deleted, _ = Training.objects.filter(pk=training_id, tenant=request.tenant).delete()
    if not deleted:
        deny(request, "training_not_in_scope", str(training_id))
        raise ApiError("Teste não encontrado.", 404)
    return JsonResponse({"ok": True})


# --------------------------------------------------------------------------- API: gravações

@never_cache
@require_http_methods(["GET", "POST"])
@api(roles=[EMPLOYEE])
def simulator_recordings(request):
    if request.method == "POST":
        if request.content_type != "application/json":
            raise ApiError("Envie somente a transcrição em JSON.", 415)
        data = body(request)
        if data.keys() - {"confirmed", "transcript", "duration_s"}:
            raise ApiError("A gravação aceita apenas texto, duração e confirmação.")
        if data.get("confirmed") is not True:
            raise ApiError("Revise e confirme a transcrição antes de salvar.")
        transcript = text_field(data, "transcript", 8000)
        duration_s = data.get("duration_s")
        if type(duration_s) is not int or not 0 <= duration_s <= 480:
            raise ApiError("Duração inválida.")

    try:
        base, section_url, save_transcript = recording_destination(request.member)
        if request.method == "GET":
            return JsonResponse({"section_url": section_url})
        record_id = save_transcript(request.member, transcript=transcript, duration_s=duration_s, knowledge_base=base)
    except RecordingUnavailable as exc:
        raise ApiError(str(exc), 503) from exc
    record_id = str(record_id).strip() if record_id is not None else ""
    if not record_id:
        raise ApiError("O módulo de gravações não confirmou que o texto foi salvo.", 503)
    return JsonResponse({"id": record_id}, status=201)


@require_POST
@api(roles=[EMPLOYEE])
def recording_create(request):
    if request.POST.get("confirmed") != "true":
        raise ApiError("Revise e confirme a gravação antes de enviar.")
    transcript = request.POST.get("transcript", "").strip()[:8000]
    audio = request.FILES.get("audio")
    if not audio and not transcript:
        raise ApiError("A gravação está vazia.")
    mime = ""
    if audio:
        mime = (audio.content_type or "").split(";")[0].strip()
        if not mime.startswith("audio/"):
            raise ApiError("Arquivo de áudio inválido.")
        if audio.size > settings.MAX_RECORDING_BYTES:
            raise ApiError("Gravação muito longa para esta fase (máx. 15 MB).")
    try:
        duration = max(0, min(int(request.POST.get("duration_s", "0")), 6 * 3600))
    except ValueError:
        duration = 0
    rec = Recording(tenant=request.tenant, user=request.user, transcript=transcript, duration_s=duration, mime=mime)
    if audio:
        ext = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a", "audio/mpeg": "mp3", "audio/wav": "wav"}.get(mime, "webm")
        rec.audio.save(f"gravacao.{ext}", audio, save=False)
    rec.save()
    return JsonResponse({"recording": recording_data(rec)}, status=201)


def scoped_recording(request, recording_id):
    qs = Recording.objects.filter(pk=recording_id, tenant=request.tenant).select_related("user__membership")
    if request.member.role == EMPLOYEE:
        qs = qs.filter(user=request.user)
    rec = qs.first()
    if not rec:
        deny(request, "recording_not_in_scope", str(recording_id))
        raise ApiError("Gravação não encontrada.", 404)
    return rec


@require_http_methods(["GET"])
@api()
def recording_audio(request, recording_id):
    rec = scoped_recording(request, recording_id)
    if not rec.audio:
        raise ApiError("Esta gravação não tem áudio.", 404)
    return FileResponse(rec.audio.open("rb"), content_type=rec.mime or "audio/webm")


@require_POST
@api(roles=[CEO])
def recording_delete(request, recording_id):
    rec = scoped_recording(request, recording_id)
    if rec.audio:
        try:
            rec.audio.delete(save=False)
        except OSError:  # Windows: arquivo ainda aberto por um player; o registro sai mesmo assim.
            pass
    rec.delete()
    return JsonResponse({"ok": True})


# --------------------------------------------------------------------------- API: conversa com o agente

@require_POST
@api({CEO, EMPLOYEE})
def ted_voice(request):
    transcript = text_field(body(request), "transcript", 1000)
    result = ted.respond(request.member, transcript, work_modules=not request.simulator_route)
    log = VoiceLog.objects.create(tenant=request.tenant, user=request.user, channel="voice", transcript=transcript,
                                  intent=result["intent"], reply=result["reply"], mode=result["mode"])
    return JsonResponse({"log_id": log.id, **result})


@require_POST
@api()
def voice(request):
    data = body(request)
    text = text_field(data, "text", 1000)
    channel = "voice" if data.get("channel") == "voice" else "text"
    mode = "demo"
    payload = {}
    if request.member.role == CEO:
        intent = manager_intent(text)
        if intent == "team_status":
            qs = list(missions_qs(request))
            c = {s: sum(1 for m in qs if m.status == s) for s in (Mission.SENT, Mission.ACCEPTED, Mission.REJECTED, Mission.COMPLETED)}
            reply = (f"Equipe: {c['sent']} aguardando resposta, {c['accepted']} aceita(s) em execução, "
                     f"{c['rejected']} recusada(s) e {c['completed']} concluída(s).")
        else:
            draft, mode = create_draft(text, employees_of(request.tenant))
            payload = {"draft": draft}
            who = draft["assignee_name"] or "responsável a definir"
            due = f" até {timezone.localtime(datetime.fromisoformat(draft['due_at'])):%H:%M}" if draft["due_at"] else ""
            reply = f"Rascunho: {draft['title'] or '(tarefa a definir)'}, para {who}{due}. Revise e confirme para enviar."
    else:
        reply, payload, intent = ted.operational_response(request.member, text)
    log = VoiceLog.objects.create(tenant=request.tenant, user=request.user, channel=channel, transcript=text, intent=intent,
                                  reply=reply, mode=mode)
    return JsonResponse({"log_id": log.id, "intent": intent, "reply": reply, "mode": mode, **payload})


@require_POST
@api()
def voice_feedback(request, log_id):
    log = VoiceLog.objects.filter(pk=log_id, tenant=request.tenant, user=request.user).first()
    if not log:
        deny(request, "voice_log_not_in_scope", str(log_id))
        raise ApiError("Registro não encontrado.", 404)
    correct = body(request).get("correct")
    if not isinstance(correct, bool):
        raise ApiError("Informe se o comando foi entendido.")
    log.correct = correct
    log.save(update_fields=["correct"])
    return JsonResponse({"ok": True})


# --------------------------------------------------------------------------- API: produtos (catálogo) e evidências

@require_http_methods(["GET", "POST"])
@api()
def catalog(request):
    if request.method == "GET":
        return JsonResponse({"items": [catalog_data(i) for i in CatalogItem.objects.filter(tenant=request.tenant)]})
    if request.member.role != CEO:
        deny(request, "role_denied", "catalog_create por funcionario")
        raise ApiError("Seu perfil não permite esta ação.", 403)
    data = body(request)
    sku = text_field(data, "sku", 40).upper()
    price = data.get("price")
    price_cents = None
    if price not in (None, ""):
        try:
            price_cents = round(float(str(price).replace("R$", "").replace(".", "").replace(",", ".").strip()) * 100) \
                if "," in str(price) else round(float(price) * 100)
        except (TypeError, ValueError):
            raise ApiError("Preço inválido. Use, por exemplo, 52,90.")
        if price_cents < 0:
            raise ApiError("Preço inválido.")
    if CatalogItem.objects.filter(tenant=request.tenant, sku=sku).exists():
        raise ApiError("Já existe um produto com esse SKU.", 409)
    item = CatalogItem.objects.create(
        tenant=request.tenant, sku=sku, name=text_field(data, "name", 160), description=text_field(data, "description", 2000),
        application=text_field(data, "application", 2000, required=False), unit=text_field(data, "unit", 20, required=False),
        price_cents=price_cents, source=f"Cadastro do CEO ({request.member.display_name})", version="v1",
        reviewed_at=timezone.localdate(),
    )
    return JsonResponse({"item": catalog_data(item)}, status=201)


@require_POST
@api(roles=[CEO])
def catalog_delete(request, sku):
    deleted, _ = CatalogItem.objects.filter(tenant=request.tenant, sku=sku).delete()
    if not deleted:
        raise ApiError("Produto não encontrado.", 404)
    return JsonResponse({"ok": True})


@require_http_methods(["GET"])
@api(roles=[CEO])
def export_csv(request):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="prontifa-evidencias-{request.tenant.slug}.csv"'
    response.write("﻿")
    writer = csv.writer(response, delimiter=";")
    writer.writerow(["tarefa", "titulo", "responsavel", "origem", "status", "prazo", "enviada", "aceita", "recusada",
                     "motivo_recusa", "concluida", "verificada", "cancelada", "envio_ate_resposta_s", "aceite_ate_conclusao_s"])

    def secs(a, b):
        return round((b - a).total_seconds()) if a and b else ""

    for m in missions_qs(request).order_by("created_at"):
        writer.writerow([m.id, m.title, m.assignee.membership.display_name, m.source, m.get_status_display(), iso(m.due_at) or "",
                         iso(m.created_at), iso(m.accepted_at) or "", iso(m.rejected_at) or "", m.reject_reason,
                         iso(m.completed_at) or "", iso(m.verified_at) or "", iso(m.cancelled_at) or "",
                         secs(m.created_at, m.accepted_at or m.rejected_at), secs(m.accepted_at, m.completed_at)])
    return response
