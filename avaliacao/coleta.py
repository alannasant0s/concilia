"""Lê do banco o que o sistema fez sozinho, sem as correções de uma pessoa."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from itertools import pairwise
from statistics import median

from apps.boletos.models import Boleto, CorrecaoBoleto
from apps.categorizacao.models import Categorizacao
from apps.conciliacao.models import Conciliacao
from apps.financeiro.models import ContaAPagar
from avaliacao.medidas import Decisao, Leitura

PAUSA = 120  # segundos; um intervalo maior indica que a leitura parou e voltou depois


def vencimentos() -> dict[int, date]:
    return dict(ContaAPagar.objects.values_list("codigo", "vencimento"))


def descricoes() -> dict[int, tuple[str, str]]:
    contas = ContaAPagar.objects.values_list("codigo", "fornecedor__nome", "descricao")
    return {codigo: (fornecedor, descricao) for codigo, fornecedor, descricao in contas}


def boletos_corrigidos() -> int:
    return CorrecaoBoleto.objects.count()


def leituras() -> dict[str, Leitura]:
    corrigidos = set(CorrecaoBoleto.objects.values_list("boleto_id", flat=True))
    return {
        b.arquivo: Leitura(
            metodo=b.metodo,
            # Um boleto corrigido por uma pessoa estava em revisão.
            lido=b.situacao == Boleto.Situacao.LIDO and b.pk not in corrigidos,
            linha_digitavel=b.linha_digitavel,
            valor=b.valor,
            vencimento=b.vencimento,
            seu_numero=b.seu_numero,
        )
        for b in Boleto.objects.all()
    }


def segundos_por_boleto() -> dict[str, float]:
    """Os boletos são lidos um por vez, então o intervalo entre dois registros é o tempo de um."""
    intervalos = defaultdict(list)
    registros = Boleto.objects.order_by("lido_em", "pk").values_list("lido_em", "metodo")
    for (anterior, _), (atual, metodo) in pairwise(registros):
        segundos = (atual - anterior).total_seconds()
        if segundos < PAUSA:
            intervalos[metodo].append(segundos)
    return {metodo: median(valores) for metodo, valores in intervalos.items()}


def conciliacoes() -> dict[int | str, list[str]]:
    obtidas = defaultdict(list)
    atuais = Conciliacao.objects.filter(atual=True).order_by("pk")
    campos = ("conta__codigo", "pagamento__codigo_barras", "situacao")
    for conta, codigo_barras, situacao in atuais.values_list(*campos):
        obtidas[codigo_barras if conta is None else conta].append(situacao)
    return dict(obtidas)


@dataclass
class Versao:
    nome: str
    versao: str
    origem: str
    limite: Decimal | None = None
    decisoes: dict[int, Decisao] = field(default_factory=dict)
    chamadas: int = 0
    tokens_entrada: int = 0
    tokens_saida: int = 0
    duracoes_ms: list[int] = field(default_factory=list)


def versoes() -> list[Versao]:
    """Uma por modelo e versão do prompt. Vale a última resposta de cada conta."""
    Origem = Categorizacao.Origem
    encontradas = {}
    registros = (
        Categorizacao.objects.filter(origem__in=[Origem.PALAVRAS_CHAVE, Origem.MODELO], falha=False)
        .select_related("conta", "categoria")
        .order_by("pk")
    )
    for r in registros:
        chave = (r.origem, r.modelo, r.versao)
        versao = encontradas.setdefault(chave, Versao(r.modelo, r.versao, r.origem))
        versao.limite = r.limite
        versao.decisoes[r.conta.codigo] = Decisao(
            categoria=r.categoria.codigo if r.categoria else None,
            aprovada=r.situacao == Categorizacao.Situacao.APROVADA,
            confianca=r.confianca,
        )
        # Uma resposta julgada de novo com outro limite não tem tokens, porque não foi chamada.
        if r.tokens_entrada:
            versao.chamadas += 1
            versao.tokens_entrada += r.tokens_entrada
            versao.tokens_saida += r.tokens_saida
        if r.duracao_ms is not None:
            versao.duracoes_ms.append(r.duracao_ms)
    return sorted(encontradas.values(), key=lambda v: (v.origem == Origem.MODELO, v.nome, v.versao))
