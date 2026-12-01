"""Respostas demonstrativas do Ted com escopo definido pelo vínculo autenticado."""

import re

from django.db.models import Count, Q
from django.utils import timezone

from .models import CatalogItem, Membership, Mission, Training
from .services import lookup_catalog, manager_intent, normalize, seller_intent


def _open_missions_reply(missions):
    if not missions:
        return "Você não tem tarefas em aberto.", {"missions": []}
    parts = []
    for mission in missions[:5]:
        due = f", até {timezone.localtime(mission.due_at):%H:%M}" if mission.due_at else ""
        parts.append(f"{mission.title} ({mission.get_status_display().lower()}{due})")
    return (f"Você tem {len(missions)} tarefa(s): " + "; ".join(parts) + ".",
            {"missions": [str(mission.id) for mission in missions]})


def operational_response(member, text, *, work_modules=True):
    """Consulta tarefas e testes atribuídos ao funcionário e o catálogo autorizado."""
    intent = seller_intent(text)
    if not work_modules and intent != "lookup_catalog":
        return "Tarefas e Aprender estão indisponíveis neste simulador.", {}, "module_unavailable"
    missions = Mission.objects.filter(tenant_id=member.tenant_id, assignee_id=member.user_id).order_by("created_at")
    if intent == "get_my_missions":
        reply, payload = _open_missions_reply(list(missions.filter(status__in=[Mission.SENT, Mission.ACCEPTED])))
        return reply, payload, intent
    if intent == "get_my_tests":
        pending = Training.objects.filter(tenant_id=member.tenant_id, assignee_id=member.user_id, completed_at__isnull=True)
        count = pending.count()
        reply = ("Você tem " + str(count) + " teste(s) para responder: " +
                 "; ".join(pending.values_list("title", flat=True)[:5]) + ". Abra Teste no relógio."
                 if count else "Você não tem testes pendentes.")
        return reply, {}, intent
    if intent in ("accept", "complete"):
        wanted = Mission.SENT if intent == "accept" else Mission.ACCEPTED
        target = missions.filter(status=wanted).first()
        if target:
            verb = "aceitar" if intent == "accept" else "concluir"
            return (f"Toque em {verb.capitalize()} para {verb} a tarefa: {target.title}.",
                    {"suggested_action": intent, "mission_id": str(target.id)}, intent)
        reply = "Não há tarefa nova para aceitar." if intent == "accept" else "Não há tarefa aceita para concluir."
        return reply, {}, intent
    return lookup_catalog(text, member.tenant, CatalogItem.objects.filter(tenant_id=member.tenant_id))


def strategic_context(member):
    """Reúne indicadores da empresa sem carregar dados individuais da equipe."""
    statuses = dict(Mission.objects.filter(tenant_id=member.tenant_id)
                    .exclude(status=Mission.CANCELLED).order_by()
                    .values_list("status").annotate(total=Count("pk")))
    trainings = Training.objects.filter(tenant_id=member.tenant_id).aggregate(
        pending=Count("pk", filter=Q(completed_at__isnull=True)),
        completed=Count("pk", filter=Q(completed_at__isnull=False)),
    )
    team_size = Membership.objects.filter(
        tenant_id=member.tenant_id, role=Membership.SELLER, user__is_active=True,
    ).count()
    return {"missions": statuses, "trainings": trainings, "team_size": team_size}


def _strategic_response(member, text):
    if manager_intent(text) != "team_status" and not re.search(
        r"\b(empresa|equipe|tarefas|treinamentos|funcionarios|indicadores)\b", normalize(text),
    ):
        return "Posso resumir a situação da empresa, das tarefas e dos treinamentos. O que você quer ouvir?", {}, "help"
    context = strategic_context(member)
    missions = context["missions"]
    trainings = context["trainings"]
    reply = (f"A empresa tem {context['team_size']} funcionários ativos. "
             f"Tarefas: {missions.get(Mission.SENT, 0)} aguardando resposta, "
             f"{missions.get(Mission.ACCEPTED, 0)} em execução, "
             f"{missions.get(Mission.REJECTED, 0)} recusadas e {missions.get(Mission.COMPLETED, 0)} concluídas. "
             f"Treinamentos: {trainings['pending']} pendentes e {trainings['completed']} concluídos.")
    return reply, {}, "team_status"


def respond(member, transcript, *, work_modules=True):
    if member.role == Membership.MANAGER:
        reply, payload, intent = _strategic_response(member, transcript)
        profile = "strategic"
    else:
        reply, payload, intent = operational_response(member, transcript, work_modules=work_modules)
        profile = "operational"
    return {"reply": reply, "intent": intent, "profile": profile, "mode": "demo", **payload}
