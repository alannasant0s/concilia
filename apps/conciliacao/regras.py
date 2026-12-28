"""Regras da conciliação, na ordem da seção 9 do PROJETO.md.

As regras olham todos os pagamentos de uma vez. Por isso, a ordem em que os arquivos chegam não
muda o resultado. Nenhuma IA participa destas decisões.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal

from apps.cnab.models import PagamentoRetorno
from apps.cnab.ocorrencias import CONFIRMADO, REJEICOES, descrever
from apps.conciliacao.models import Conciliacao
from apps.financeiro.models import ContaAPagar

Situacao = Conciliacao.Situacao
PELO_SEU_NUMERO = "seu número"
PELO_CODIGO = "código de barras"


@dataclass(frozen=True)
class Decisao:
    situacao: str
    regra: str
    conta: ContaAPagar | None = None
    pagamento: PagamentoRetorno | None = None
    criterio: str = ""
    motivos: list[str] = field(default_factory=list)
    diferenca: Decimal | None = None


def _confirmado(pagamento: PagamentoRetorno) -> bool:
    return pagamento.ocorrencias == [CONFIRMADO]


def _rejeitado(pagamento: PagamentoRetorno) -> bool:
    return any(codigo in REJEICOES for codigo in pagamento.ocorrencias)


def _listar(contas: Iterable[ContaAPagar]) -> str:
    return ", ".join(sorted(conta.seu_numero for conta in contas))


class Conciliador:
    def __init__(
        self,
        contas: Iterable[ContaAPagar],
        codigos_lidos: dict[int, str],
        pagamentos: Iterable[PagamentoRetorno],
    ):
        """codigos_lidos traz, por id da conta, o código de barras do boleto já conferido."""
        self.contas = list(contas)
        self.codigos_lidos = codigos_lidos
        self.pagamentos = list(pagamentos)
        self.por_seu_numero = {conta.seu_numero: conta for conta in self.contas}
        self.por_codigo = defaultdict(list)
        for conta in self.contas:
            if codigo := codigos_lidos.get(conta.pk):
                self.por_codigo[codigo].append(conta)

        self.pagos_por_conta = defaultdict(int)
        self.pagos_por_codigo = defaultdict(int)
        for pagamento in filter(_confirmado, self.pagamentos):
            self.pagos_por_codigo[pagamento.codigo_barras] += 1
            conta, _ = self._encontrar_conta(pagamento)
            if conta:
                self.pagos_por_conta[conta.pk] += 1

    def decidir(self) -> list[Decisao]:
        decisoes = [self._decidir_pagamento(pagamento) for pagamento in self.pagamentos]
        com_pagamento = {decisao.conta.pk for decisao in decisoes if decisao.conta}
        decisoes += [
            Decisao(Situacao.EM_ABERTO, "nenhum pagamento recebido para a conta", conta)
            for conta in self.contas
            if conta.pk not in com_pagamento
        ]
        return decisoes

    def _encontrar_conta(self, pagamento: PagamentoRetorno) -> tuple[ContaAPagar | None, str]:
        if conta := self.por_seu_numero.get(pagamento.seu_numero):
            return conta, PELO_SEU_NUMERO
        candidatas = self.por_codigo.get(pagamento.codigo_barras, [])
        if len(candidatas) == 1:
            return candidatas[0], PELO_CODIGO
        return None, ""  # nenhuma, ou mais de uma: o sistema não escolhe

    def _decidir_pagamento(self, pagamento: PagamentoRetorno) -> Decisao:
        conta, criterio = self._encontrar_conta(pagamento)
        base = {"conta": conta, "pagamento": pagamento, "criterio": criterio}

        if _rejeitado(pagamento):
            motivos = [descrever(codigo) for codigo in pagamento.ocorrencias]
            return Decisao(Situacao.REJEITADO, "o banco rejeitou", motivos=motivos, **base)
        if not _confirmado(pagamento):
            codigos = ", ".join(pagamento.ocorrencias)
            motivo = f"o código {codigos} do banco não confirma nem rejeita o pagamento"
            return Decisao(
                Situacao.EM_REVISAO, "resposta do banco inconclusiva", motivos=[motivo], **base
            )
        if conta is None:
            candidatas = self.por_codigo.get(pagamento.codigo_barras, [])
            if candidatas:
                motivo = f"o código de barras é de mais de uma conta: {_listar(candidatas)}"
                return Decisao(
                    Situacao.DUPLICIDADE, "código de barras repetido", motivos=[motivo], **base
                )
            motivo = "nenhuma conta com esse seu número ou código de barras"
            return Decisao(
                Situacao.SEM_CORRESPONDENCIA, "conta não encontrada", motivos=[motivo], **base
            )

        # A primeira verificação que falha define a situação; as demais também são mostradas.
        falhas = [
            *self._verificar_duplicidade(conta, pagamento),
            *self._verificar_boleto(conta, pagamento),
            *self._verificar_valor(conta, pagamento),
            *self._verificar_leitura(conta),
        ]
        diferenca = pagamento.valor_pago - conta.valor
        if not falhas:
            return Decisao(
                Situacao.CONCILIADO, "conta, boleto e valor coincidem", diferenca=diferenca, **base
            )
        situacao, regra, _ = falhas[0]
        motivos = [motivo for _, _, motivo in falhas]
        return Decisao(situacao, regra, motivos=motivos, diferenca=diferenca, **base)

    def _verificar_duplicidade(self, conta, pagamento):
        if self.pagos_por_conta[conta.pk] > 1:
            quantidade = self.pagos_por_conta[conta.pk]
            yield (
                Situacao.DUPLICIDADE,
                "conta com mais de um pagamento",
                f"a conta tem {quantidade} pagamentos confirmados",
            )
        iguais = self.por_codigo.get(self.codigos_lidos.get(conta.pk), [])
        outras = [outra for outra in iguais if outra.pk != conta.pk]
        if outras:
            yield (
                Situacao.DUPLICIDADE,
                "código de barras repetido",
                f"o mesmo código de barras está em outra conta: {_listar(outras)}",
            )
        elif self.pagos_por_codigo[pagamento.codigo_barras] > self.pagos_por_conta[conta.pk]:
            yield (
                Situacao.DUPLICIDADE,
                "boleto pago mais de uma vez",
                "o mesmo código de barras aparece no pagamento de outra conta",
            )

    def _verificar_boleto(self, conta, pagamento):
        codigo = self.codigos_lidos.get(conta.pk)
        if codigo and codigo != pagamento.codigo_barras:
            yield (
                Situacao.DIVERGENCIA_BOLETO,
                "código de barras diferente",
                "o código de barras pago não é o do boleto da conta",
            )

    def _verificar_valor(self, conta, pagamento):
        if pagamento.valor_pago != conta.valor:
            yield (
                Situacao.DIVERGENCIA_VALOR,
                "valor pago diferente",
                f"valor da conta: {conta.valor}, valor pago: {pagamento.valor_pago}",
            )

    def _verificar_leitura(self, conta):
        if conta.pk not in self.codigos_lidos:
            yield (
                Situacao.EM_REVISAO,
                "boleto da conta não conferido",
                "o boleto da conta não foi lido ou está em revisão",
            )
