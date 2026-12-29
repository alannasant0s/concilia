from django.core.management.base import BaseCommand, CommandError

from apps.categorizacao.categorizadores import (
    ConfiguracaoInvalida,
    criar_categorizador,
    limite_de,
)
from apps.categorizacao.servico import categorizar
from apps.financeiro.models import CategoriaContabil


class Command(BaseCommand):
    help = "Sugere a categoria contábil das contas, com a versão escolhida no .env."

    def add_arguments(self, parser):
        # O padrão pequeno evita gastar com 500 contas por engano.
        parser.add_argument("--quantidade", type=int, default=10, help="contas por vez (10)")
        parser.add_argument("--todas", action="store_true", help="processa todas as que faltam")

    def handle(self, *args, quantidade, todas, **opcoes):
        if quantidade < 1:
            raise CommandError("A quantidade deve ser maior que zero.")
        try:
            categorizador = criar_categorizador()
            limite = limite_de(categorizador)
        except ConfiguracaoInvalida as erro:
            raise CommandError(str(erro)) from None
        if not CategoriaContabil.objects.exists():
            raise CommandError("Importe o plano de contas antes, com o comando importar_csvs.")

        self.stdout.write(f"Versão: {categorizador.modelo}, limite de confiança {limite}")
        resumo = categorizar(categorizador, None if todas else quantidade)
        if resumo.reavaliadas:
            self.stdout.write(f"{resumo.reavaliadas} respostas julgadas de novo com esse limite")
        self.stdout.write(
            f"{resumo.aprovadas} aprovadas, {resumo.em_revisao} em revisão, {resumo.falhas} falhas"
        )
        self.stdout.write(
            f"Uso: {resumo.tokens_entrada} tokens de entrada e {resumo.tokens_saida} de saída"
        )
        if resumo.interrompida:
            raise CommandError(
                "O serviço falhou ou atingiu o limite de uso. As contas que faltam podem ser "
                "revisadas por uma pessoa ou processadas depois, com o mesmo comando."
            )
