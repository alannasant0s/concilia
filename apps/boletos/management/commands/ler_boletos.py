from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.boletos.models import Boleto
from apps.boletos.servico import registrar_boleto
from apps.financeiro.models import ContaAPagar


class Command(BaseCommand):
    help = "Lê os boletos em PDF de uma pasta e os compara com as contas a pagar."

    def add_arguments(self, parser):
        parser.add_argument("pasta", type=Path)

    def handle(self, *args, pasta, **opcoes):
        # Sem as contas, todos os boletos iriam para revisão.
        if not ContaAPagar.objects.exists():
            raise CommandError("Importe as contas antes, com o comando importar_csvs.")
        arquivos = sorted(Path(pasta).glob("*.pdf"))
        if not arquivos:
            raise CommandError(f"Nenhum PDF encontrado em {pasta}")

        lidos = em_revisao = repetidos = 0
        for arquivo in arquivos:
            boleto, novo = registrar_boleto(arquivo.name, arquivo.read_bytes())
            if not novo:
                repetidos += 1
            elif boleto.situacao == Boleto.Situacao.LIDO:
                lidos += 1
            else:
                em_revisao += 1
                self.stdout.write(f"{boleto.arquivo}: {'; '.join(boleto.motivos)}")
        self.stdout.write(f"{lidos} lidos, {em_revisao} em revisão, {repetidos} já processados")
