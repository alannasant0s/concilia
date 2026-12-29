from collections import Counter
from dataclasses import dataclass

from django.db import transaction
from django.utils import timezone

from apps.boletos.models import Boleto
from apps.cnab.models import PagamentoRetorno
from apps.conciliacao.models import Conciliacao
from apps.conciliacao.regras import Conciliador
from apps.financeiro.models import ContaAPagar


@dataclass(frozen=True)
class Resumo:
    situacoes: Counter
    alteradas: int


def _chave(decisao) -> tuple[int | None, int | None]:
    """A decisão é sobre um pagamento ou, sem pagamento, sobre uma conta em aberto."""
    if decisao.pagamento is not None:
        return decisao.pagamento.pk, None
    return None, decisao.conta.pk


def _conteudo(decisao) -> tuple:
    conta = decisao.conta.pk if decisao.conta else None
    return (
        decisao.situacao,
        decisao.regra,
        conta,
        decisao.criterio,
        decisao.motivos,
        decisao.diferenca,
    )


@transaction.atomic
def conciliar() -> Resumo:
    """Aplica as regras a tudo e grava só o que mudou. Decisões antigas ficam no histórico."""
    lidos = Boleto.objects.filter(situacao=Boleto.Situacao.LIDO)
    decisoes = Conciliador(
        contas=ContaAPagar.objects.all(),
        codigos_lidos=dict(lidos.values_list("conta_id", "codigo_barras")),
        pagamentos=PagamentoRetorno.objects.all(),
    ).decidir()

    # A trava impede que duas execuções ao mesmo tempo gravem decisões repetidas.
    atuais = {
        _chave(atual): atual
        for atual in Conciliacao.objects.select_for_update(of=("self",))
        .filter(atual=True)
        .select_related("conta", "pagamento")
    }
    novas = []
    for decisao in decisoes:
        atual = atuais.pop(_chave(decisao), None)
        if atual is None or _conteudo(atual) != _conteudo(decisao):
            novas.append((decisao, atual))

    # O que sobrou em atuais não vale mais, como a conta em aberto que recebeu pagamento.
    antigas = [atual.pk for _, atual in novas if atual] + [atual.pk for atual in atuais.values()]
    Conciliacao.objects.filter(pk__in=antigas).update(atual=False, substituida_em=timezone.now())
    Conciliacao.objects.bulk_create(Conciliacao(**vars(decisao)) for decisao, _ in novas)
    return Resumo(Counter(decisao.situacao for decisao in decisoes), len(novas))


def conciliar_apos_correcao(**_) -> None:
    """A conta corrigida não espera o próximo comando."""
    conciliar()
