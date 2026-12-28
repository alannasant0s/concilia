from decimal import Decimal

import pytest

from apps.cnab.leitor import RetornoInvalido, ler_retorno
from gerador.dados import gerar
from gerador.retorno import montar_retorno

DADOS = gerar(2026)
PAGAMENTOS = [p for p in DADOS.pagamentos if not p.rejeitado][:2]


def linhas_do_retorno(com_autenticacao=False):
    texto = montar_retorno(DADOS, PAGAMENTOS, 1, com_autenticacao)
    return texto.removesuffix("\r\n").split("\r\n")


def trocar(linhas, indice, inicio, texto):
    """Troca o texto a partir de uma posição do manual, que começa em 1."""
    linha = linhas[indice]
    linhas[indice] = linha[: inicio - 1] + texto + linha[inicio - 1 + len(texto) :]
    return linhas


def ler(linhas, fim="\r\n"):
    return ler_retorno((fim.join(linhas) + fim).encode("latin-1"))


@pytest.mark.parametrize("fim", ["\r\n", "\n"])
@pytest.mark.parametrize("com_autenticacao", [False, True])
def test_le_os_pagamentos(fim, com_autenticacao):
    retorno = ler(linhas_do_retorno(com_autenticacao), fim)

    assert retorno.avisos == []
    assert retorno.banco == "999"
    assert len(retorno.pagamentos) == 2
    for lido, original in zip(retorno.pagamentos, PAGAMENTOS, strict=True):
        assert lido.seu_numero == original.seu_numero
        assert lido.codigo_barras == original.codigo_barras
        assert lido.valor_pago == original.valor_pago
        assert isinstance(lido.valor_pago, Decimal)
        assert lido.vencimento == original.vencimento
        assert lido.data_pagamento == original.data_pagamento
        assert lido.beneficiario_cnpj == original.beneficiario.cnpj
        assert lido.ocorrencias == ("00",)
        assert bool(lido.autenticacao) == com_autenticacao


def test_campos_nao_usados_podem_vir_em_branco():
    linhas = linhas_do_retorno()
    trocar(linhas, 0, 226, " " * 15)
    trocar(linhas, 1, 213, " " * 5)
    trocar(linhas, 2, 223, "  ")
    trocar(linhas, -2, 60, " " * 6)
    trocar(linhas, -1, 30, " " * 6)
    assert len(ler(linhas).pagamentos) == 2


def test_codigo_de_barras_que_comeca_com_52_na_posicao_do_registro_opcional():
    linhas = trocar(linhas_do_retorno(), 2, 18, "52")
    assert ler(linhas).pagamentos[0].codigo_barras.startswith("52")


def test_varias_ocorrencias_e_datas_zeradas():
    linhas = trocar(linhas_do_retorno(), 2, 231, "AGCC      ")
    trocar(linhas, 2, 145, "00000000")
    pagamento = ler(linhas).pagamentos[0]
    assert pagamento.ocorrencias == ("AG", "CC")
    assert pagamento.data_pagamento is None


@pytest.mark.parametrize(("posicao", "nome"), [(18, "lotes"), (24, "registros")])
def test_total_do_arquivo_errado_gera_aviso(posicao, nome):
    retorno = ler(trocar(linhas_do_retorno(), -1, posicao, "000099"))
    assert len(retorno.pagamentos) == 2
    assert len(retorno.avisos) == 1
    assert nome in retorno.avisos[0] and "99" in retorno.avisos[0]


@pytest.mark.parametrize(
    ("indice", "posicao", "texto", "motivo"),
    [
        (0, 143, "1", "linha 1: o arquivo é uma remessa"),
        (0, 181, "PREVIA    J", "prévia"),
        (0, 181, "CONSOLIDADO", "CONSOLIDADO"),
        (0, 8, "1", "linha 1"),
        (-1, 8, "5", "linha 8"),
        (3, 1, "001", "linha 4: banco"),
        (3, 4, "0002", "linha 4: lote"),
        (3, 9, "00009", "linha 4: sequência"),
        (2, 14, "A", "linha 3: segmento A"),
        (2, 18, "X", "linha 3: código de barras"),
        (2, 153, "ABC", "linha 3: valor pago"),
        (2, 145, "31022026", "linha 3: data do pagamento"),
        (2, 231, " " * 10, "linha 3: ocorrência"),
        (-2, 18, "000099", "linha 7: o lote informa 99 registros"),
        (-2, 24, "000000000000000001", "linha 7: o lote informa total de 0.01"),
    ],
)
def test_arquivo_invalido_e_recusado_com_linha_e_motivo(indice, posicao, texto, motivo):
    with pytest.raises(RetornoInvalido) as erro:
        ler(trocar(linhas_do_retorno(), indice, posicao, texto))
    assert motivo in str(erro.value)


def test_linha_com_tamanho_errado_e_recusada():
    linhas = linhas_do_retorno()
    linhas[2] = linhas[2][:-1]
    with pytest.raises(RetornoInvalido, match="linha 3: tem 239 posições"):
        ler(linhas)


@pytest.mark.parametrize("removida", [1, 2, 3, -2, -1])
def test_registro_faltando_e_recusado(removida):
    linhas = linhas_do_retorno()
    del linhas[removida]
    with pytest.raises(RetornoInvalido):
        ler(linhas)


@pytest.mark.parametrize("conteudo", [b"", b"\r\n", b"qualquer coisa"])
def test_conteudo_que_nao_e_cnab_e_recusado(conteudo):
    with pytest.raises(RetornoInvalido):
        ler_retorno(conteudo)
