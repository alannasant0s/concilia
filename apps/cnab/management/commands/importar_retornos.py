from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.cnab.leitor import RetornoInvalido
from apps.cnab.servico import importar_retorno
from config.comandos import adicionar_opcao_usuario, buscar_usuario


class Command(BaseCommand):
    help = "Importa os retornos CNAB 240 (.ret) de uma pasta."

    def add_arguments(self, parser):
        parser.add_argument("pasta", type=Path)
        adicionar_opcao_usuario(parser)

    def handle(self, *args, pasta, usuario=None, **opcoes):
        caminhos = sorted(Path(pasta).glob("*.ret"))
        if not caminhos:
            raise CommandError(f"Nenhum arquivo .ret encontrado em {pasta}")
        responsavel = buscar_usuario(usuario)

        recusados = 0
        for caminho in caminhos:
            try:
                arquivo, novo = importar_retorno(caminho.name, caminho.read_bytes(), responsavel)
            except RetornoInvalido as erro:
                recusados += 1
                self.stdout.write(f"{caminho.name} recusado: {erro}")
                continue
            if not novo:
                self.stdout.write(f"{caminho.name}: já importado, nada mudou")
                continue
            self.stdout.write(f"{caminho.name}: {arquivo.quantidade} pagamentos")
            for aviso in arquivo.avisos:
                self.stdout.write(f"{caminho.name}: aviso, {aviso}")
        if recusados:
            plural = "s" if recusados > 1 else ""
            raise CommandError(f"{recusados} arquivo{plural} recusado{plural}")
