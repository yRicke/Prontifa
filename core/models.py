"""Modelo de dados da Fase 1.

Contrato mínimo do Manual de Campo (seção 06 / Engenharia):
- Identidade: tenant_id, user_id, role — validados no servidor em toda leitura e escrita.
- Missão: id, tenant_id, creator_id, assignee_id, descrição, prazo, status,
  created_at, accepted_at, completed_at.
- Eventos: mission_created, assigned, accepted, completed, cancelled (+ verified),
  com idempotência e trilha de auditoria.
- Catálogo: SKU, descrição, fonte, versão e data.
"""
import uuid

from django.conf import settings
from django.db import models


class Tenant(models.Model):
    """Empresa / laboratório. Núcleo comum, adaptador por segmento."""

    SEGMENTS = [
        ("matcon", "Materiais de construção"),
        ("varejo", "Varejo / franquia"),
        ("agro", "Revenda agro"),
        ("autopecas", "Autopeças"),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=120)
    segment = models.CharField(max_length=20, choices=SEGMENTS)
    city = models.CharField(max_length=120, blank=True)
    # Mensagem usada quando a pergunta exige um especialista humano.
    escalation_note = models.CharField(max_length=240, blank=True)

    def __str__(self):
        return self.name


class Membership(models.Model):
    # Só o CEO cadastra atividades (painel). Funcionários recebem, confirmam e concluem (celular/relógio).
    MANAGER = "ceo"
    SELLER = "funcionario"
    ROLES = [(MANAGER, "CEO"), (SELLER, "Funcionário")]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="membership")
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="members")
    role = models.CharField(max_length=20, choices=ROLES)
    display_name = models.CharField(max_length=120)
    employee_code = models.CharField(max_length=16, null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant", "employee_code"], name="unique_employee_code_per_tenant"),
            models.CheckConstraint(condition=models.Q(employee_code__isnull=True) | models.Q(role="funcionario"),
                                   name="employee_code_requires_employee_role"),
        ]

    def __str__(self):
        return f"{self.display_name} ({self.role} / {self.tenant.slug})"


class Mission(models.Model):
    SENT = "sent"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    STATUSES = [
        (SENT, "Enviada"),
        (ACCEPTED, "Aceita"),
        (REJECTED, "Recusada"),
        (COMPLETED, "Concluída"),
        (CANCELLED, "Cancelada"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="missions")
    creator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_missions")
    assignee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="assigned_missions")
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    due_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=STATUSES, default=SENT)
    # "voice" quando o rascunho veio de um comando de voz; o registro da missão é a fonte de verdade.
    source = models.CharField(max_length=10, default="text")
    origin_text = models.TextField(blank=True)
    idempotency_key = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    # Recusar exige motivo: o CEO precisa saber por que a tarefa não foi aceita.
    reject_reason = models.TextField(blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant", "idempotency_key"], name="unique_mission_idempotency"),
        ]
        ordering = ["-created_at"]


class MissionEvent(models.Model):
    """Trilha de auditoria imutável de cada mudança de missão."""

    TYPES = ["mission_created", "assigned", "accepted", "rejected", "completed", "verified", "cancelled"]
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="events")
    mission = models.ForeignKey(Mission, on_delete=models.CASCADE, related_name="events")
    type = models.CharField(max_length=30)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    occurred_at = models.DateTimeField(auto_now_add=True)
    payload = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["occurred_at", "id"]


class CatalogItem(models.Model):
    """Catálogo pequeno, autorizado e revisado. Sem fonte válida, o sistema informa o limite."""

    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="catalog")
    sku = models.CharField(max_length=40)
    name = models.CharField(max_length=160)
    description = models.TextField()
    application = models.TextField(blank=True)
    unit = models.CharField(max_length=20, blank=True)
    # Preço é opcional: se ausente, o Prontifa diz que não consta na fonte. Nunca inventar.
    price_cents = models.PositiveIntegerField(null=True, blank=True)
    source = models.CharField(max_length=160)
    version = models.CharField(max_length=20)
    reviewed_at = models.DateField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tenant", "sku"], name="unique_tenant_sku")]
        ordering = ["name"]


class VoiceLog(models.Model):
    """Registro de cada comando (voz ou texto) para medir acertos e falhas."""

    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="voice_logs")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    channel = models.CharField(max_length=10, default="voice")
    transcript = models.TextField()
    intent = models.CharField(max_length=30)
    reply = models.TextField()
    mode = models.CharField(max_length=10, default="demo")
    correct = models.BooleanField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class SecurityEvent(models.Model):
    """Tentativas negadas (outra empresa, outro perfil). Meta da fase: zero incidentes críticos."""

    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, null=True, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    action = models.CharField(max_length=60)
    detail = models.CharField(max_length=240, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Training(models.Model):
    """Teste/questionário sobre a função que o funcionário executa. Criado pelo CEO, respondido no relógio."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="trainings")
    creator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_trainings")
    assignee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="trainings")
    title = models.CharField(max_length=160)
    instructions = models.TextField(blank=True)
    idempotency_key = models.CharField(max_length=64, null=True, blank=True)
    # [{"prompt": str, "options": [str, ...], "correct": int}] — "correct" nunca vai para o relógio.
    questions = models.JSONField(default=list)
    answers = models.JSONField(null=True, blank=True)
    score = models.PositiveSmallIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["tenant", "idempotency_key"], name="unique_training_idempotency")]


def recording_path(instance, filename):
    return f"recordings/{instance.tenant_id}/{instance.id}.{filename.rsplit('.', 1)[-1][:5]}"


class Recording(models.Model):
    """Gravação de áudio iniciada explicitamente pelo funcionário no relógio, revisada antes do envio.
    Sem escuta contínua. Arquivo fora da pasta pública; só o CEO da empresa e o autor acessam."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="recordings")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="recordings")
    audio = models.FileField(upload_to=recording_path, blank=True)
    mime = models.CharField(max_length=60, blank=True)
    duration_s = models.PositiveIntegerField(default=0)
    transcript = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


def knowledge_path(document, filename):
    return f"knowledge/{document.tenant_id}/{document.id}.pdf"


class KnowledgeDocument(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="knowledge_documents")
    uploader = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    name = models.CharField(max_length=160)
    pdf = models.FileField(upload_to=knowledge_path)
    passages = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class Report(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="reports")
    creator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    period_start = models.DateTimeField()
    period_end = models.DateTimeField()
    snapshot = models.JSONField()

    class Meta:
        ordering = ["-period_end"]
