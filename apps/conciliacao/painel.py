"""Os números da tela inicial, contados direto das decisões atuais."""

from django.db.models import Count

from apps.conciliacao.models import Conciliacao

Situacao = Conciliacao.Situacao

GRUPOS = {
    "Conciliados": [Situacao.CONCILIADO],
    "Pendentes": [Situacao.EM_ABERTO, Situacao.EM_REVISAO],
    "Divergências": [
        Situacao.DIVERGENCIA_VALOR,
        Situacao.DIVERGENCIA_BOLETO,
        Situacao.DUPLICIDADE,
        Situacao.REJEITADO,
        Situacao.SEM_CORRESPONDENCIA,
    ],
}


def montar_painel() -> dict:
    atuais = Conciliacao.objects.filter(atual=True).order_by()
    contagem = dict(atuais.values_list("situacao").annotate(Count("pk")))
    grupos = []
    for nome, situacoes in GRUPOS.items():
        linhas = [
            {"situacao": s.value, "nome": s.label, "total": contagem.get(s.value, 0)}
            for s in situacoes
        ]
        grupos.append(
            {"nome": nome, "linhas": linhas, "total": sum(linha["total"] for linha in linhas)}
        )
    return {"grupos": grupos, "total": sum(contagem.values())}
