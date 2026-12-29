"""A comparação mais simples: repetir a categoria já usada para a mesma frase.

Serve para saber se o modelo ganha de uma tabela montada com o histórico. Fica na avaliação, porque
aprende com as categorias corretas do gabarito, que a aplicação não lê.
"""

import re
from collections import Counter
from typing import NamedTuple

from avaliacao.medidas import Decisao

MES = re.compile(r"\b(?:jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)/\d{4}\b")


class Exemplo(NamedTuple):
    fornecedor: str
    descricao: str
    categoria: str


def frase(descricao: str) -> str:
    """A descrição sem o que muda de uma conta para outra: mês e números."""
    return re.sub(r"\d+", "#", MES.sub("mês", descricao.lower()))


def consultar(historico: list[Exemplo], fornecedor: str, descricao: str) -> Decisao:
    """Aprova só a frase que sempre teve a mesma categoria. O resto vai para revisão."""
    da_frase = Counter(e.categoria for e in historico if frase(e.descricao) == frase(descricao))
    do_fornecedor = Counter(e.categoria for e in historico if e.fornecedor == fornecedor)
    contagem = da_frase or do_fornecedor
    if not contagem:
        return Decisao(categoria=None, aprovada=False, confianca=None)
    mais_usada = min(contagem, key=lambda categoria: (-contagem[categoria], categoria))
    return Decisao(categoria=mais_usada, aprovada=len(da_frase) == 1, confianca=None)
