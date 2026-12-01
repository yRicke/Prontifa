"""Dados FICTÍCIOS de demonstração da Fase 1.

Quatro laboratórios (Tijolão/MATCON, GoldKo, revenda agro, autopeças) compartilham o mesmo núcleo.
Nenhum preço, produto ou pessoa aqui é real. Não usar em produção.
"""
import os
from datetime import date

from django.contrib.auth import get_user_model
from django.db import transaction

from .models import CatalogItem, Membership, Tenant

# Senha das contas de TESTE (somente ambiente local). Pode ser trocada no .env.
DEMO_PASSWORD = os.getenv("PRONTIFA_DEMO_PASSWORD", "prontifa-demo")

SOURCE_DATE = date(2026, 11, 30)

TENANTS = [
    {
        "slug": "tijolao", "name": "Tijolão (demonstração)", "segment": "matcon", "city": "Quirinópolis – GO",
        "escalation_note": "Encaminhe ao CEO ou ao responsável técnico da obra.",
        "ceo": ("ceo.tijolao", "CEO Demo"),
        "catalog": [
            ("ARG-AC1-20", "Argamassa colante AC-I 20 kg", "Argamassa colante para assentamento de cerâmica em áreas internas.",
             "Pisos e paredes internas, conforme embalagem do fabricante.", "saco", 2490),
            ("ARG-AC3-20", "Argamassa colante AC-III 20 kg", "Argamassa colante de alta aderência.",
             "Porcelanato e áreas externas, conforme embalagem do fabricante.", "saco", 5290),
            ("CIM-CPII-50", "Cimento CP II 50 kg", "Cimento Portland composto.", "Uso geral, conforme embalagem.", "saco", 3990),
            ("REJ-FLEX-1", "Rejunte flexível 1 kg", "Rejunte para juntas de até 5 mm.", "", "kg", None),
            ("TIJ-8F", "Tijolo cerâmico 8 furos", "Bloco cerâmico de vedação 9x19x19 cm.", "", "milheiro", 89000),
        ],
    },
    {
        "slug": "goldko", "name": "GoldKo (demonstração)", "segment": "varejo", "city": "",
        "escalation_note": "Encaminhe ao CEO.",
        "ceo": ("ceo.goldko", "CEO GoldKo Demo"),
        "catalog": [
            ("KIT-PRES-01", "Kit presente fictício", "Kit de demonstração para treino de venda complementar.", "", "kit", 9990),
            ("CX-GIFT-P", "Caixa presente P", "Embalagem para kits.", "", "un", 1500),
        ],
    },
    {
        "slug": "agro", "name": "Revenda Agro (demonstração)", "segment": "agro", "city": "",
        "escalation_note": "Recomendação técnica só com o agrônomo responsável e a bula oficial.",
        "ceo": ("ceo.agro", "CEO Agro Demo"),
        "catalog": [
            ("AGR-FERT-NPK", "Fertilizante NPK fictício 25 kg", "Produto fictício para teste de consulta.",
             "Consulte a bula oficial e o agrônomo responsável.", "saco", None),
            ("AGR-PULV-20", "Pulverizador costal 20 L", "Equipamento manual de pulverização.", "", "un", 34900),
        ],
    },
    {
        "slug": "autopecas", "name": "Autopeças (demonstração)", "segment": "autopecas", "city": "",
        "escalation_note": "Compatibilidade não verificada: confirme no catálogo do fabricante com o CEO.",
        "ceo": ("ceo.autopecas", "CEO Autopeças Demo"),
        "catalog": [
            ("FLT-OL-1001", "Filtro de óleo ref. 1001 (fictício)", "Filtro de óleo de demonstração.",
             "Compatibilidade verificada na fonte: Modelo Demo A 1.0 (2018–2022).", "un", 3290),
            ("PST-FR-220", "Pastilha de freio ref. 220 (fictícia)", "Jogo de pastilhas dianteiras.",
             "Compatibilidade verificada na fonte: Modelo Demo B 1.6 (2015–2020).", "jogo", 11900),
        ],
    },
]
DEMO_CEO_USERNAMES = tuple(spec["ceo"][0] for spec in TENANTS)


@transaction.atomic
def seed(password=None):
    password = password or DEMO_PASSWORD
    User = get_user_model()
    created = 0
    for spec in TENANTS:
        tenant, _ = Tenant.objects.update_or_create(
            slug=spec["slug"],
            defaults={k: spec[k] for k in ("name", "segment", "city", "escalation_note")},
        )
        username, display = spec["ceo"]
        user, was_created = User.objects.get_or_create(username=username)
        if was_created:
            user.set_password(password)
            user.save(update_fields=["password"])
            created += 1
        Membership.objects.get_or_create(user=user, defaults={"tenant": tenant, "role": Membership.MANAGER,
                                                             "display_name": display})
        for sku, name, description, application, unit, price in spec["catalog"]:
            CatalogItem.objects.update_or_create(
                tenant=tenant, sku=sku,
                defaults={"name": name, "description": description, "application": application, "unit": unit,
                          "price_cents": price, "source": f"Catálogo fictício {tenant.name}", "version": "v1",
                          "reviewed_at": SOURCE_DATE},
            )
    return created
