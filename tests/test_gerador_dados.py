import csv
from collections import Counter, defaultdict
from dataclasses import fields
from decimal import Decimal
from pathlib import Path

import pytest

from apps.boletos.codigos import ler_codigo_barras, validar_codigo_barras
from gerador.arquivos import gravar_csvs
from gerador.catalogo import CATEGORIAS
from gerador.cnpj import digitos_cnpj
from gerador.dados import Problema, Situacao, gerar

QUANTIDADES = {
    Problema.VALOR_DIFERENTE: 20,
    Problema.DUPLICADO: 15,
    Problema.REJEITADO: 12,
    Problema.PDF_RUIM: 16,
    Problema.DESCRICAO_VAGA: 12,
}


@pytest.fixture(scope="module")
def dados():
    return gerar(2026)


def test_mesma_semente_gera_os_mesmos_dados(dados):
    assert gerar(2026) == dados
    assert gerar(7) != dados


def test_quantidades_da_secao_6(dados):
    assert len(dados.fornecedores) == 40
    assert len(dados.contas) == 500
    assert {c.vencimento.year for c in dados.contas} == {2026}
    assert {c.vencimento.month for c in dados.contas} == set(range(1, 13))
    problemas = Counter(c.problema for c in dados.contas if c.problema)
    assert problemas == QUANTIDADES
    assert sum(1 for p in dados.pagamentos if p.conta_id is None) == 10


def test_problemas_aparecem_em_desenvolvimento_e_teste(dados):
    for problema in QUANTIDADES:
        meses = [c.vencimento.month for c in dados.contas if c.problema == problema]
        assert any(m <= 8 for m in meses) and sum(m >= 9 for m in meses) >= 4


def test_duplicadas_repetem_o_boleto_e_tem_seu_numero_proprio(dados):
    por_codigo = defaultdict(list)
    for conta in dados.contas:
        por_codigo[conta.codigo_barras].append(conta)
    grupos = [g for g in por_codigo.values() if len(g) > 1]

    assert len(grupos) == 15
    for grupo in grupos:
        assert len(grupo) == 2
        assert sorted(c.problema is None for c in grupo) == [False, True]
        assert len({c.seu_numero for c in grupo}) == 2
        assert len({(c.fornecedor_id, c.valor, c.vencimento) for c in grupo}) == 1
        assert {c.situacao for c in grupo} == {Situacao.DUPLICIDADE}


def test_identificadores_unicos(dados):
    assert len({c.id for c in dados.contas}) == 500
    assert len({c.boleto for c in dados.contas}) == 500
    numeros = [c.seu_numero for c in dados.contas]
    numeros += [p.seu_numero for p in dados.pagamentos if p.conta_id is None]
    assert len(set(numeros)) == 510
    assert max(map(len, numeros)) <= 20


def test_situacoes_do_gabarito(dados):
    assert Counter(c.situacao for c in dados.contas) == {
        Situacao.DIVERGENCIA_VALOR: 20,
        Situacao.DUPLICIDADE: 30,
        Situacao.REJEITADO: 12,
        Situacao.EM_ABERTO: 25,
        Situacao.CONCILIADO: 413,
    }


def test_pagamentos_combinam_com_a_situacao(dados):
    pagos = {p.conta_id: p for p in dados.pagamentos if p.conta_id}
    assert len(dados.pagamentos) == 475 + 10
    for conta in dados.contas:
        pagamento = pagos.get(conta.id)
        if conta.situacao == Situacao.EM_ABERTO:
            assert pagamento is None
            continue
        assert pagamento.seu_numero == conta.seu_numero
        assert pagamento.codigo_barras == conta.codigo_barras
        assert pagamento.rejeitado == (conta.situacao == Situacao.REJEITADO)
        total = pagamento.valor_titulo - pagamento.desconto + pagamento.acrescimo
        assert pagamento.valor_pago == total
        divergente = conta.situacao == Situacao.DIVERGENCIA_VALOR
        assert (pagamento.valor_pago != conta.valor) == divergente


def test_extras_nao_correspondem_a_nenhuma_conta(dados):
    codigos = {c.codigo_barras for c in dados.contas}
    for extra in (p for p in dados.pagamentos if p.conta_id is None):
        validar_codigo_barras(extra.codigo_barras)
        assert extra.codigo_barras not in codigos


def test_codigo_de_barras_combina_com_a_conta(dados):
    for conta in dados.contas:
        lido = ler_codigo_barras(conta.codigo_barras)
        assert (lido.banco, lido.valor, lido.vencimento) == ("999", conta.valor, conta.vencimento)


def test_cnpj_tem_digito_incorreto_de_proposito(dados):
    assert digitos_cnpj("112223330001") == "81"  # exemplo público de cálculo
    cnpjs = [f.cnpj for f in dados.fornecedores] + [dados.pagador.cnpj]
    assert len(set(cnpjs)) == 41
    for cnpj in cnpjs:
        assert len(cnpj) == 14 and cnpj.isdigit()
        assert cnpj[12:] != digitos_cnpj(cnpj[:12])


def test_fornecedores_com_mais_de_uma_categoria(dados):
    categorias = defaultdict(set)
    for conta in dados.contas:
        categorias[conta.fornecedor_id].add(conta.categoria)
    assert len(categorias) == 40
    assert sum(len(c) > 1 for c in categorias.values()) >= 8
    assert {c.categoria for c in dados.contas} == set(CATEGORIAS)
    assert len({f.nome for f in dados.fornecedores}) == 40


def test_nenhum_valor_em_float(dados):
    for lista in (dados.contas, dados.pagamentos):
        for item in lista:
            valores = [getattr(item, c.name) for c in fields(item)]
            assert not any(isinstance(v, float) for v in valores)
    for conta in dados.contas:
        assert conta.valor > 0 and conta.valor.as_tuple().exponent == -2


def ler(caminho):
    with open(caminho, encoding="utf-8", newline="") as arquivo:
        return list(csv.DictReader(arquivo))


def test_csvs(dados, tmp_path):
    gravar_csvs(dados, tmp_path / "a")
    gravar_csvs(gerar(2026), tmp_path / "b")
    nomes = [
        "fornecedores.csv",
        "contas_a_pagar.csv",
        "plano_de_contas.csv",
        "gabarito/gabarito.csv",
    ]
    for nome in nomes:
        assert (tmp_path / "a" / nome).read_bytes() == (tmp_path / "b" / nome).read_bytes()

    contas = ler(tmp_path / "a/contas_a_pagar.csv")
    assert list(contas[0]) == [
        "id",
        "fornecedor_id",
        "descricao",
        "valor",
        "vencimento",
        "seu_numero",
    ]
    assert sum(Decimal(c["valor"]) for c in contas) == sum(c.valor for c in dados.contas)

    gabarito = ler(tmp_path / "a/gabarito/gabarito.csv")
    assert len(gabarito) == 510
    extras = [g for g in gabarito if not g["conta_id"]]
    assert {g["situacao_correta"] for g in extras} == {"sem_correspondencia"}
    assert len(extras) == 10


def test_aplicacao_nao_le_o_gabarito():
    for arquivo in Path("apps").rglob("*.py"):
        assert "gabarito" not in arquivo.read_text(encoding="utf-8").lower(), arquivo
