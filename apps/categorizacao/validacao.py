"""Confere a resposta de qualquer uma das versões antes de o sistema confiar nela."""

import json
from collections.abc import Collection
from dataclasses import dataclass, field
from decimal import Decimal

CAMPOS = {"categoria", "confianca", "justificativa"}
INICIO_DO_MOTIVO = "confiança "
JSON_INVALIDO = "a resposta não é um JSON válido no formato esperado"


@dataclass(frozen=True)
class Sugestao:
    categoria: str | None = None
    confianca: Decimal | None = None
    justificativa: str = ""
    motivos: list[str] = field(default_factory=list)


def _recusar_constante(nome):
    raise ValueError(f"{nome} não é um número")


def _ler(texto: str) -> dict | None:
    try:
        dados = json.loads(texto, parse_float=Decimal, parse_constant=_recusar_constante)
    except ValueError:
        return None
    if not isinstance(dados, dict) or set(dados) != CAMPOS:
        return None
    confianca = dados["confianca"]
    if type(confianca) not in (int, Decimal) or not 0 <= confianca <= 1:
        return None
    if not isinstance(dados["justificativa"], str):
        return None
    if "\x00" in f"{dados['justificativa']}{dados['categoria']}":  # o PostgreSQL recusa
        return None
    if not isinstance(dados["categoria"], str | None):
        return None
    return dados


def motivo_da_confianca(confianca: Decimal, limite: Decimal) -> list[str]:
    if confianca >= limite:
        return []
    return [f"{INICIO_DO_MOTIVO}{confianca:.2f} abaixo do limite {limite:.2f}".replace(".", ",")]


def interpretar(texto: str, categorias: Collection[str], limite: Decimal) -> Sugestao:
    """Devolve a sugestão. Se houver motivos, ela precisa da revisão de uma pessoa."""
    dados = _ler(texto)
    if dados is None:
        return Sugestao(motivos=[JSON_INVALIDO])

    motivos = []
    categoria = dados["categoria"]
    confianca = Decimal(dados["confianca"])
    if categoria is None:
        motivos.append("nenhuma categoria sugerida")
    elif categoria not in categorias:
        motivos.append(f"a categoria {categoria[:20]} não existe no plano de contas")
        categoria = None
    motivos += motivo_da_confianca(confianca, limite)
    return Sugestao(categoria, confianca, dados["justificativa"], motivos)
