"""Cria os dados fictícios em memória. A mesma semente produz sempre o mesmo resultado."""

from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from random import Random

from faker import Faker

from apps.boletos.codigos import montar_codigo_barras
from gerador.catalogo import CATEGORIAS, DESCRICOES_VAGAS, FORNECEDORES
from gerador.cnpj import cnpj_ficticio

ANO = 2026
BANCO = "999"
TOTAL_CONTAS = 500
TOTAL_EXTRAS = 10
TOTAL_EM_ABERTO = 25
ULTIMO_MES_DESENVOLVIMENTO = 8
CENTAVO = Decimal("0.01")
MESES = "jan fev mar abr mai jun jul ago set out nov dez".split()


class Problema(StrEnum):
    VALOR_DIFERENTE = "valor_diferente"
    DUPLICADO = "boleto_duplicado"
    REJEITADO = "pagamento_rejeitado"
    PDF_RUIM = "pdf_ruim"
    DESCRICAO_VAGA = "descricao_vaga"
    SEM_CONTA = "pagamento_sem_conta"


class Situacao(StrEnum):
    CONCILIADO = "conciliado"
    REJEITADO = "rejeitado"
    SEM_CORRESPONDENCIA = "sem_correspondencia"
    DUPLICIDADE = "suspeita_de_duplicidade"
    DIVERGENCIA_VALOR = "divergencia_de_valor"
    EM_ABERTO = "em_aberto"


@dataclass(frozen=True)
class Empresa:
    id: int
    nome: str
    cnpj: str
    endereco: str


@dataclass(frozen=True)
class Conta:
    id: int
    fornecedor_id: int
    descricao: str
    valor: Decimal
    vencimento: date
    seu_numero: str
    codigo_barras: str
    boleto: str  # nome do PDF, sem relação com o id da conta
    categoria: str
    problema: Problema | None = None
    situacao: Situacao = Situacao.CONCILIADO


@dataclass(frozen=True)
class Pagamento:
    id: int
    conta_id: int | None
    seu_numero: str
    codigo_barras: str
    beneficiario: Empresa
    valor_titulo: Decimal
    desconto: Decimal
    acrescimo: Decimal
    vencimento: date
    data_pagamento: date
    rejeitado: bool

    @property
    def valor_pago(self) -> Decimal:
        return self.valor_titulo - self.desconto + self.acrescimo


@dataclass(frozen=True)
class Dados:
    semente: int
    pagador: Empresa
    fornecedores: tuple[Empresa, ...]
    contas: tuple[Conta, ...]
    pagamentos: tuple[Pagamento, ...]


def _dia_util(dia: date) -> date:
    """Passa sábado e domingo para segunda. Feriados não são considerados."""
    return dia + timedelta(days={5: 2, 6: 1}.get(dia.weekday(), 0))


def _sortear_vencimento(sorteio: Random, mes: int) -> date:
    while True:
        dia = date(ANO, mes, sorteio.randint(1, 28))
        if dia.weekday() < 5:
            return dia


def _descrever(sorteio: Random, modelos: tuple[str, ...], mes: int) -> str:
    modelo = sorteio.choice(modelos)
    return modelo.format(mes=f"{MESES[mes - 1]}/{ANO}", num=sorteio.randint(1000, 9999))


def _criar_empresa(fake: Faker, id: int, nome: str) -> Empresa:
    sorteio = fake.random
    endereco = f"{fake.street_name()}, {sorteio.randint(10, 1999)}, Cidade Fictícia/ZZ"
    return Empresa(id, nome, cnpj_ficticio(sorteio), endereco)


def _codigo_barras(sorteio: Random, fornecedor_id: int, sequencia: int, vencimento, valor) -> str:
    # Campo livre inventado: fornecedor (5), sequência (10) e números sorteados (10).
    campo_livre = f"{fornecedor_id:05d}{sequencia:010d}{sorteio.randrange(10**10):010d}"
    return montar_codigo_barras(BANCO, vencimento, valor, campo_livre)


def _em_desenvolvimento(conta: Conta) -> bool:
    return conta.vencimento.month <= ULTIMO_MES_DESENVOLVIMENTO


class _Gerador:
    def __init__(self, semente: int):
        self.semente = semente
        self.fake = Faker("pt_BR")
        self.fake.seed_instance(semente)
        self.sorteio = self.fake.random

    def gerar(self) -> Dados:
        pagador = _criar_empresa(self.fake, 0, "Comércio Exemplar Fictício Ltda")
        self.fornecedores = tuple(
            _criar_empresa(self.fake, i, f"{nome} Ltda")
            for i, (nome, _) in enumerate(FORNECEDORES, start=1)
        )
        self.contas = {i: self._criar_conta(i) for i in range(1, TOTAL_CONTAS + 1)}
        self.livres = set(self.contas)  # contas que ainda podem receber um problema
        self._inserir_problemas()
        return Dados(
            self.semente,
            pagador,
            self.fornecedores,
            tuple(self.contas.values()),
            self._criar_pagamentos(),
        )

    def _sortear_compra(self, fornecedor_id: int, mes: int) -> tuple[str, str, Decimal, date]:
        codigo = self.sorteio.choice(FORNECEDORES[fornecedor_id - 1][1])
        categoria = CATEGORIAS[codigo]
        centavos = self.sorteio.randint(categoria.valor_minimo * 100, categoria.valor_maximo * 100)
        return (
            codigo,
            _descrever(self.sorteio, categoria.descricoes, mes),
            Decimal(centavos).scaleb(-2),
            _sortear_vencimento(self.sorteio, mes),
        )

    def _criar_conta(self, id: int) -> Conta:
        if id == 1:
            self.nomes_boletos = [f"boleto_{n:03d}.pdf" for n in range(1, TOTAL_CONTAS + 1)]
            self.sorteio.shuffle(self.nomes_boletos)
        fornecedor_id = (id - 1) % len(FORNECEDORES) + 1
        # O deslocamento a cada volta faz cada fornecedor passar por meses variados.
        mes = (id - 1 + (id - 1) // len(FORNECEDORES)) % 12 + 1
        categoria, descricao, valor, vencimento = self._sortear_compra(fornecedor_id, mes)
        return Conta(
            id=id,
            fornecedor_id=fornecedor_id,
            descricao=descricao,
            valor=valor,
            vencimento=vencimento,
            seu_numero=f"CP{ANO}{id:05d}",
            codigo_barras=_codigo_barras(self.sorteio, fornecedor_id, id, vencimento, valor),
            boleto=self.nomes_boletos[id - 1],
            categoria=categoria,
        )

    def _escolher(self, quantidade: int, aceita=lambda conta: True) -> list[int]:
        """Escolhe contas livres: dois terços no desenvolvimento e o resto no teste."""
        no_desenvolvimento = round(quantidade * 2 / 3)
        escolhidas = []
        for desenvolvimento, parte in (
            (True, no_desenvolvimento),
            (False, quantidade - no_desenvolvimento),
        ):
            candidatas = [
                i
                for i in sorted(self.livres)
                if _em_desenvolvimento(self.contas[i]) == desenvolvimento and aceita(self.contas[i])
            ]
            escolhidas += self.sorteio.sample(candidatas, parte)
        self.livres -= set(escolhidas)
        return escolhidas

    def _alterar(self, id: int, **campos) -> None:
        self.contas[id] = replace(self.contas[id], **campos)

    def _inserir_problemas(self) -> None:
        self._duplicar_boletos(15)
        for id in self._escolher(20):
            self._alterar(
                id, problema=Problema.VALOR_DIFERENTE, situacao=Situacao.DIVERGENCIA_VALOR
            )
        for id in self._escolher(12):
            self._alterar(id, problema=Problema.REJEITADO, situacao=Situacao.REJEITADO)
        for id in self._escolher(16):
            self._alterar(id, problema=Problema.PDF_RUIM)
        # Só fornecedores com várias categorias: nos demais, o nome já entregaria a resposta.
        for id in self._escolher(12, lambda c: len(FORNECEDORES[c.fornecedor_id - 1][1]) > 1):
            mes = self.contas[id].vencimento.month
            descricao = _descrever(self.sorteio, DESCRICOES_VAGAS, mes)
            self._alterar(id, problema=Problema.DESCRICAO_VAGA, descricao=descricao)
        for id in self._escolher(TOTAL_EM_ABERTO):
            self._alterar(id, situacao=Situacao.EM_ABERTO)

    def _duplicar_boletos(self, quantidade: int) -> None:
        for id in self._escolher(quantidade):
            original = self.contas[id]
            periodo = _em_desenvolvimento(original)
            copia_id = self.sorteio.choice(
                [i for i in sorted(self.livres) if _em_desenvolvimento(self.contas[i]) == periodo]
            )
            self.livres.remove(copia_id)
            copia = self.contas[copia_id]
            self._alterar(id, situacao=Situacao.DUPLICIDADE)
            self.contas[copia_id] = replace(
                original,
                id=copia.id,
                seu_numero=copia.seu_numero,
                boleto=copia.boleto,
                problema=Problema.DUPLICADO,
                situacao=Situacao.DUPLICIDADE,
            )

    def _criar_pagamentos(self) -> tuple[Pagamento, ...]:
        pagamentos = [
            self._pagar(conta)
            for conta in self.contas.values()
            if conta.situacao != Situacao.EM_ABERTO
        ]
        pagamentos += [self._criar_extra(n) for n in range(1, TOTAL_EXTRAS + 1)]
        # Ordem de data, para os extras não ficarem todos no fim e o id não entregar a resposta.
        pagamentos.sort(key=lambda p: (p.data_pagamento, p.seu_numero))
        return tuple(replace(p, id=i) for i, p in enumerate(pagamentos, start=1))

    def _pagar(self, conta: Conta) -> Pagamento:
        desconto = acrescimo = Decimal("0.00")
        data_pagamento = conta.vencimento
        if conta.situacao == Situacao.DIVERGENCIA_VALOR:
            if self.sorteio.random() < 0.5:  # pago antes, com desconto de 2% a 10%
                data_pagamento -= timedelta(days=7)
                taxa = Decimal(self.sorteio.randint(2, 10)) / 100
                desconto = (conta.valor * taxa).quantize(CENTAVO, ROUND_HALF_UP)
            else:  # pago com atraso: multa de 2% e juros de 0,033% ao dia
                data_pagamento = _dia_util(
                    conta.vencimento + timedelta(days=self.sorteio.randint(1, 20))
                )
                dias = (data_pagamento - conta.vencimento).days
                taxa = Decimal("0.02") + Decimal("0.00033") * dias
                acrescimo = (conta.valor * taxa).quantize(CENTAVO, ROUND_HALF_UP)
        return Pagamento(
            id=0,
            conta_id=conta.id,
            seu_numero=conta.seu_numero,
            codigo_barras=conta.codigo_barras,
            beneficiario=self.fornecedores[conta.fornecedor_id - 1],
            valor_titulo=conta.valor,
            desconto=desconto,
            acrescimo=acrescimo,
            vencimento=conta.vencimento,
            data_pagamento=data_pagamento,
            rejeitado=conta.situacao == Situacao.REJEITADO,
        )

    def _criar_extra(self, numero: int) -> Pagamento:
        """Pagamento que não veio de nenhuma conta. Fornecedor real do cenário, número alheio."""
        fornecedor_id = self.sorteio.randint(1, len(FORNECEDORES))
        _, _, valor, vencimento = self._sortear_compra(fornecedor_id, numero)
        sequencia = TOTAL_CONTAS + numero
        return Pagamento(
            id=0,
            conta_id=None,
            seu_numero=f"CP{ANO}{sequencia:05d}",
            codigo_barras=_codigo_barras(self.sorteio, fornecedor_id, sequencia, vencimento, valor),
            beneficiario=self.fornecedores[fornecedor_id - 1],
            valor_titulo=valor,
            desconto=Decimal("0.00"),
            acrescimo=Decimal("0.00"),
            vencimento=vencimento,
            data_pagamento=vencimento,
            rejeitado=False,
        )


def gerar(semente: int) -> Dados:
    return _Gerador(semente).gerar()
