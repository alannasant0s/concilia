"""Pede as sugestões, confere e registra. A decisão de uma pessoa nunca é substituída."""

from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.categorizacao.categorizadores import Categorizador, FalhaDoModelo, LimiteDeUso, Pedido
from apps.categorizacao.models import Categorizacao
from apps.categorizacao.validacao import interpretar
from apps.financeiro.models import CategoriaContabil, ContaAPagar

FALHAS_SEGUIDAS = 3

Origem = Categorizacao.Origem
Situacao = Categorizacao.Situacao


class DecisaoDesatualizada(Exception):
    """A conta recebeu outra decisão depois que a tela foi aberta."""


@dataclass
class Resumo:
    aprovadas: int = 0
    em_revisao: int = 0
    falhas: int = 0
    tokens_entrada: int = 0
    tokens_saida: int = 0
    interrompida: bool = False

    @property
    def processadas(self) -> int:
        return self.aprovadas + self.em_revisao


def contas_a_processar(categorizador: Categorizador):
    """Fora as já decididas por uma pessoa e as já respondidas por esta mesma versão."""
    humanas = Categorizacao.objects.filter(atual=True, origem=Origem.PESSOA)
    respondidas = Categorizacao.objects.filter(
        origem=categorizador.origem,
        modelo=categorizador.modelo,
        versao=categorizador.versao,
        falha=False,
    )
    return (
        ContaAPagar.objects.select_related("fornecedor")
        .exclude(pk__in=humanas.values("conta"))
        .exclude(pk__in=respondidas.values("conta"))
        .order_by("vencimento", "codigo")
    )


def _bloquear_e_buscar_atual(conta: ContaAPagar) -> Categorizacao | None:
    """A trava na conta impede duas decisões ao mesmo tempo. Exige uma transação aberta."""
    ContaAPagar.objects.select_for_update().get(pk=conta.pk)
    return Categorizacao.objects.filter(conta=conta, atual=True).first()


def _substituir(atual: Categorizacao | None) -> None:
    if atual:
        atual.atual = False
        atual.substituida_em = timezone.now()
        atual.save(update_fields=["atual", "substituida_em"])


@transaction.atomic
def _registrar(nova: Categorizacao) -> None:
    atual = _bloquear_e_buscar_atual(nova.conta)
    if nova.falha and atual:
        repetida = (atual.modelo, atual.versao, atual.motivos) == (
            nova.modelo,
            nova.versao,
            nova.motivos,
        )
        if not atual.falha or repetida:
            return
    if atual and atual.origem == Origem.PESSOA:
        # A pessoa decidiu enquanto o modelo respondia. A resposta fica só no histórico.
        nova.atual = False
        nova.substituida_em = timezone.now()
    else:
        _substituir(atual)
    nova.save()


def categorizar(categorizador: Categorizador, quantidade: int | None = None) -> Resumo:
    limite = Decimal(settings.CATEGORIZACAO_LIMITE)
    plano = {categoria.codigo: categoria for categoria in CategoriaContabil.objects.all()}
    categorias = tuple((codigo, categoria.nome) for codigo, categoria in plano.items())
    resumo = Resumo()
    seguidas = 0

    for conta in list(contas_a_processar(categorizador)[:quantidade]):
        nova = Categorizacao(
            conta=conta,
            origem=categorizador.origem,
            modelo=categorizador.modelo,
            versao=categorizador.versao,
            limite=limite,
        )
        pedido = Pedido(conta.fornecedor.nome, conta.descricao, conta.valor, categorias)
        # A chamada fica fora da transação, para uma API lenta não prender o banco.
        try:
            resposta = categorizador.categorizar(pedido)
        except FalhaDoModelo as erro:
            nova.falha = True
            nova.situacao = Situacao.REVISAO
            nova.motivos = [str(erro)]
            _registrar(nova)
            resumo.falhas += 1
            seguidas += 1
            if seguidas == FALHAS_SEGUIDAS or isinstance(erro, LimiteDeUso):
                resumo.interrompida = True
                break
            continue

        seguidas = 0
        nova.tokens_entrada = resposta.tokens_entrada
        nova.tokens_saida = resposta.tokens_saida
        if resposta.problema:
            nova.motivos = [resposta.problema]
        else:
            sugestao = interpretar(resposta.texto, plano, limite)
            nova.categoria = plano.get(sugestao.categoria)
            if sugestao.confianca is not None:
                # Para baixo, para 0,7999 não aparecer como 0,800.
                nova.confianca = sugestao.confianca.quantize(Decimal("0.001"), ROUND_DOWN)
            nova.justificativa = sugestao.justificativa
            nova.motivos = sugestao.motivos
        nova.situacao = Situacao.REVISAO if nova.motivos else Situacao.APROVADA
        _registrar(nova)

        resumo.tokens_entrada += resposta.tokens_entrada
        resumo.tokens_saida += resposta.tokens_saida
        if nova.motivos:
            resumo.em_revisao += 1
        else:
            resumo.aprovadas += 1
    return resumo


@transaction.atomic
def registrar_decisao_humana(
    conta: ContaAPagar,
    categoria: CategoriaContabil,
    usuario,
    observacao: str,
    anterior: int | None,
) -> Categorizacao:
    """anterior é a decisão que a pessoa viu na tela. Se já mudou, ela precisa olhar de novo."""
    atual = _bloquear_e_buscar_atual(conta)
    if (atual.pk if atual else None) != anterior:
        raise DecisaoDesatualizada
    _substituir(atual)
    return Categorizacao.objects.create(
        conta=conta,
        categoria=categoria,
        origem=Origem.PESSOA,
        situacao=Situacao.APROVADA,
        usuario=usuario,
        observacao=observacao,
    )
