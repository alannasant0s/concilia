from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.financeiro.importacao import ErroImportacao, importar_arquivo
from apps.financeiro.models import Importacao

# A ordem importa: a conta precisa que o fornecedor já exista.
ORDEM = (Importacao.Tipo.PLANO_DE_CONTAS, Importacao.Tipo.FORNECEDORES, Importacao.Tipo.CONTAS)


class Command(BaseCommand):
    help = "Importa plano de contas, fornecedores e contas a pagar de uma pasta."

    def add_arguments(self, parser):
        parser.add_argument("pasta", type=Path)
        parser.add_argument("--usuario", help="nome do usuário responsável pela importação")

    def handle(self, *args, pasta, usuario=None, **opcoes):
        caminhos = {tipo: Path(pasta) / f"{tipo}.csv" for tipo in ORDEM}
        for caminho in caminhos.values():
            if not caminho.is_file():
                raise CommandError(f"Arquivo não encontrado: {caminho}")
        responsavel = self._buscar_usuario(usuario)

        for tipo, caminho in caminhos.items():
            try:
                resultado = importar_arquivo(tipo, caminho.name, caminho.read_bytes(), responsavel)
            except ErroImportacao as erro:
                raise CommandError(str(erro)) from erro
            registro = resultado.importacao
            if resultado.ja_importado:
                self.stdout.write(f"{caminho.name}: já importado, nada mudou")
            else:
                self.stdout.write(
                    f"{caminho.name}: {registro.linhas_lidas} linhas lidas, "
                    f"{registro.linhas_novas} novas"
                )

    def _buscar_usuario(self, nome):
        if not nome:
            return None
        Usuario = get_user_model()
        try:
            return Usuario.objects.get_by_natural_key(nome)
        except Usuario.DoesNotExist:
            raise CommandError(f"Usuário não encontrado: {nome}") from None
