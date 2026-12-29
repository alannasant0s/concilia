"""Os cálculos do relatório. Não usam o banco, então podem ser conferidos à mão nos testes.

Erro sem aviso é um caso errado que o sistema tratou como certo, sem mandar para revisão.
"""

from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal

from apps.boletos.codigos import codigo_para_linha, ler_codigo_barras
from avaliacao.gabarito import Caso

INICIO_DO_TESTE = date(2026, 9, 1)


# Leitura dos boletos


@dataclass(frozen=True)
class Leitura:
    metodo: str
    lido: bool
    linha_digitavel: str
    valor: Decimal | None
    vencimento: date | None
    seu_numero: str


@dataclass
class MedidaLeitura:
    total: int = 0
    certos: int = 0
    em_revisao: int = 0
    erros_sem_aviso: list[str] = field(default_factory=list)


def _leitura_certa(caso: Caso, leitura: Leitura) -> bool:
    esperado = ler_codigo_barras(caso.codigo_barras)
    return (
        leitura.linha_digitavel,
        leitura.valor,
        leitura.vencimento,
        leitura.seu_numero,
    ) == (
        codigo_para_linha(caso.codigo_barras),
        esperado.valor,
        esperado.vencimento,
        caso.seu_numero,
    )


def medir_leitura(casos: list[Caso], leituras: dict[str, Leitura]) -> dict[str, MedidaLeitura]:
    medidas = defaultdict(MedidaLeitura)
    for caso in casos:
        if caso.conta is None:
            continue  # pagamento extra não tem PDF
        leitura = leituras.get(caso.boleto)
        medida = medidas[leitura.metodo if leitura else "não processado"]
        medida.total += 1
        if leitura is None:
            continue
        if not leitura.lido:
            medida.em_revisao += 1
        elif _leitura_certa(caso, leitura):
            medida.certos += 1
        else:
            medida.erros_sem_aviso.append(caso.boleto)
    return dict(medidas)


# Conciliação


@dataclass
class MedidaConciliacao:
    total: int = 0
    certos: int = 0
    por_situacao: dict[str, list[int]] = field(default_factory=dict)  # certos e total
    diferentes: list[tuple[str, str, str]] = field(default_factory=list)
    erros_sem_aviso: list[str] = field(default_factory=list)


def medir_conciliacao(casos: list[Caso], obtidas: dict[int | str, list[str]]) -> MedidaConciliacao:
    """A chave de obtidas é o código da conta ou, sem conta, o código de barras do pagamento."""
    medida = MedidaConciliacao(total=len(casos))
    sobras = dict(obtidas)
    for caso in casos:
        chave = caso.codigo_barras if caso.conta is None else caso.conta
        situacoes = sobras.pop(chave, [])
        contagem = medida.por_situacao.setdefault(caso.situacao, [0, 0])
        contagem[1] += 1
        if situacoes == [caso.situacao]:
            medida.certos += 1
            contagem[0] += 1
            continue
        nome = f"pagamento {chave}" if caso.conta is None else f"conta {chave}"
        obtida = " e ".join(situacoes) or "sem resultado"
        medida.diferentes.append((nome, caso.situacao, obtida))
        if "conciliado" in situacoes:
            medida.erros_sem_aviso.append(nome)
    for chave, situacoes in sobras.items():
        nome = f"pagamento {chave}" if isinstance(chave, str) else f"conta {chave}"
        medida.diferentes.append((nome, "fora do gabarito", " e ".join(situacoes)))
        if "conciliado" in situacoes:
            medida.erros_sem_aviso.append(nome)
    return medida


# Categorias


@dataclass(frozen=True)
class Decisao:
    categoria: str | None
    aprovada: bool
    confianca: Decimal | None


@dataclass
class MedidaCategorias:
    total: int = 0
    respondidas: int = 0
    certas: int = 0
    em_revisao: int = 0
    vagas: int = 0
    vagas_em_revisao: int = 0
    erros_sem_aviso: list[int] = field(default_factory=list)


def medir_categorias(casos: list[Caso], decisoes: dict[int, Decisao]) -> MedidaCategorias:
    medida = MedidaCategorias()
    for caso in casos:
        if caso.conta is None:
            continue
        medida.total += 1
        medida.vagas += caso.vaga
        decisao = decisoes.get(caso.conta)
        if decisao is None:
            continue
        medida.respondidas += 1
        certa = decisao.categoria == caso.categoria
        medida.certas += certa
        if not decisao.aprovada:
            medida.em_revisao += 1
            medida.vagas_em_revisao += caso.vaga
        elif not certa:
            medida.erros_sem_aviso.append(caso.conta)
    return medida


def com_limite(decisoes: dict[int, Decisao], limite: Decimal) -> dict[int, Decisao]:
    """Como ficariam as mesmas respostas com outro limite de confiança."""
    return {
        conta: replace(
            decisao,
            aprovada=decisao.categoria is not None
            and decisao.confianca is not None
            and decisao.confianca >= limite,
        )
        for conta, decisao in decisoes.items()
    }


def separar_periodos(
    casos: list[Caso], vencimentos: dict[int, date]
) -> tuple[list[Caso], list[Caso]]:
    """Janeiro a agosto serve para ajustar o sistema. Setembro a dezembro, só para medir."""
    das_contas = [caso for caso in casos if caso.conta is not None]
    antes = [c for c in das_contas if vencimentos[c.conta] < INICIO_DO_TESTE]
    depois = [c for c in das_contas if vencimentos[c.conta] >= INICIO_DO_TESTE]
    return antes, depois
