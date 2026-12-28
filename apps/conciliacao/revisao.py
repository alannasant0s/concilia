"""Fila de pendências da conciliação e registro da conclusão de uma pessoa."""

from django.db import transaction
from django.db.models import OuterRef, Q, Subquery

from apps.conciliacao.models import Conciliacao, RevisaoConciliacao


class NaoPodeSerRevisada(Exception):
    """A decisão já foi substituída ou está conciliada."""


def com_ultima_conclusao():
    ultima = RevisaoConciliacao.objects.filter(conciliacao=OuterRef("pk"))
    return Conciliacao.objects.filter(atual=True).annotate(
        ultima_conclusao=Subquery(ultima.values("conclusao")[:1])
    )


def pendentes():
    """Só "conciliado" dispensa revisão. Aguardar informação não encerra a pendência."""
    return (
        com_ultima_conclusao()
        .exclude(situacao=Conciliacao.Situacao.CONCILIADO)
        .filter(
            Q(ultima_conclusao=None) | Q(ultima_conclusao=RevisaoConciliacao.Conclusao.AGUARDANDO)
        )
    )


@transaction.atomic
def registrar_conclusao(conciliacao_id: int, conclusao: str, observacao: str, usuario):
    decisao = Conciliacao.objects.select_for_update().get(pk=conciliacao_id)
    if not decisao.atual or decisao.situacao == Conciliacao.Situacao.CONCILIADO:
        raise NaoPodeSerRevisada
    return RevisaoConciliacao.objects.create(
        conciliacao=decisao, conclusao=conclusao, observacao=observacao, usuario=usuario
    )
