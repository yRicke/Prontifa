from django.core.management.base import BaseCommand

from core.seed import DEMO_PASSWORD, seed


class Command(BaseCommand):
    help = "Cria empresas, contas de CEO e catálogos FICTÍCIOS da Fase 1."

    def handle(self, *args, **options):
        created = seed()
        self.stdout.write(self.style.SUCCESS(f"Dados fictícios prontos ({created} conta(s) nova(s))."))
        self.stdout.write(f"Senha das contas de teste: {DEMO_PASSWORD}  (altere PRONTIFA_DEMO_PASSWORD no .env)")
        self.stdout.write("CEO: ceo.tijolao. Cadastre os funcionários na área Funcionários do painel.")
