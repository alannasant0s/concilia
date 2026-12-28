from django.core.management.base import BaseCommand

from apps.conciliacao.models import Conciliacao
from apps.conciliacao.servico import conciliar


class Command(BaseCommand):
    help = "Compara os pagamentos do banco com as contas e registra a situação de cada um."

    def handle(self, *args, **opcoes):
        resumo = conciliar()
        for situacao, nome in Conciliacao.Situacao.choices:
            self.stdout.write(f"{nome}: {resumo.situacoes[situacao]}")
        self.stdout.write(f"{resumo.alteradas} decisões novas ou alteradas")
