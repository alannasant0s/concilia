"""As posições abaixo foram transcritas do manual do BB, sem usar o layout do código."""

from collections import Counter
from datetime import date
from decimal import Decimal

import pytest

from apps.cnab.layout import REGISTROS, LayoutInvalido, montar_linha
from gerador.dados import Dados, Empresa, Pagamento, gerar
from gerador.retorno import CODIGOS_REJEICAO, gravar_retornos, montar_retorno

PAGADOR = Empresa(0, "Pagadora Exemplo Ltda", "11222333000100", "")
BENEFICIARIO = Empresa(1, "Seguradora Amparúnia de Nome Muito Comprido Ltda", "44555666000100", "")
CODIGO = "9999" + "1" + "1313" + "0000010000" + "0" * 25


def pos(linha, inicio, fim):
    """Posições como no manual: começam em 1 e incluem o fim."""
    return linha[inicio - 1 : fim]


def pagamento(**mudancas):
    campos = {
        "id": 1,
        "conta_id": 1,
        "seu_numero": "CP202600001",
        "codigo_barras": CODIGO,
        "beneficiario": BENEFICIARIO,
        "valor_titulo": Decimal("100.00"),
        "desconto": Decimal("0.00"),
        "acrescimo": Decimal("2.33"),
        "vencimento": date(2026, 1, 1),
        "data_pagamento": date(2026, 1, 11),
        "rejeitado": False,
    }
    return Pagamento(**(campos | mudancas))


@pytest.fixture(scope="module")
def linhas():
    dados = Dados(1, PAGADOR, (BENEFICIARIO,), (), ())
    desconto = pagamento(
        id=2, seu_numero="CP202600002", desconto=Decimal("10.00"), acrescimo=Decimal("0.00")
    )
    texto = montar_retorno(dados, [pagamento(), desconto], sequencia=7)
    assert texto.endswith("\r\n")
    return texto.removesuffix("\r\n").split("\r\n")


def test_ordem_e_tamanho_dos_registros(linhas):
    assert [len(linha) for linha in linhas] == [240] * 8
    assert [pos(linha, 8, 8) for linha in linhas] == list("01333359")
    assert {pos(linha, 1, 3) for linha in linhas} == {"999"}
    assert [pos(linha, 4, 7) for linha in linhas] == ["0000"] + ["0001"] * 6 + ["9999"]


def test_cabecalho_do_arquivo(linhas):
    linha = linhas[0]
    assert pos(linha, 18, 32) == "2" + "11222333000100"
    assert pos(linha, 42, 45) == "0126"
    assert pos(linha, 51, 52) == "TS"
    assert pos(linha, 73, 102).rstrip() == "PAGADORA EXEMPLO LTDA"
    assert pos(linha, 103, 132).rstrip() == "BANCO FICTICIO"
    assert pos(linha, 143, 143) == "2"
    assert pos(linha, 144, 151) == "12012026"
    assert pos(linha, 158, 163) == "000007"
    assert pos(linha, 181, 191) == "PROCESSAMEJ"


def test_cabecalho_do_lote(linhas):
    linha = linhas[1]
    assert pos(linha, 9, 13) == "C" + "98" + "30"
    assert pos(linha, 18, 32) == "2" + "11222333000100"


def test_segmento_j(linhas):
    linha = linhas[2]
    assert pos(linha, 9, 17) == "00001" + "J" + "0" + "00"
    assert pos(linha, 18, 61) == CODIGO
    assert pos(linha, 62, 91) == "SEGURADORA AMPARUNIA DE NOME M"
    assert pos(linha, 92, 99) == "01012026"
    assert pos(linha, 100, 114) == "000000000010000"
    assert pos(linha, 115, 129) == "000000000000000"
    assert pos(linha, 130, 144) == "000000000000233"
    assert pos(linha, 145, 152) == "11012026"
    assert pos(linha, 153, 167) == "000000000010233"
    assert pos(linha, 183, 202) == "CP202600001".ljust(20)
    assert pos(linha, 223, 224) == "09"
    assert pos(linha, 231, 240) == "00".ljust(10)


def test_segmento_j52(linhas):
    linha = linhas[3]
    assert pos(linha, 9, 19) == "00002" + "J" + " " + "00" + "52"
    assert pos(linha, 20, 35) == "2" + "011222333000100"
    assert pos(linha, 36, 75).rstrip() == "PAGADORA EXEMPLO LTDA"
    assert pos(linha, 76, 91) == "2" + "044555666000100"
    assert pos(linha, 92, 131) == "SEGURADORA AMPARUNIA DE NOME MUITO COMPR"
    assert pos(linha, 132, 147) == "0" * 16
    assert pos(linha, 148, 240).strip() == ""


def test_finais_do_lote_e_do_arquivo(linhas):
    lote, arquivo = linhas[-2:]
    assert pos(lote, 18, 23) == "000006"
    assert pos(lote, 24, 41) == "000000000000019233"  # 102,33 + 90,00
    assert pos(arquivo, 18, 23) == "000001"
    assert pos(arquivo, 24, 29) == "000008"


def test_pagamento_rejeitado_traz_codigo_do_manual():
    dados = Dados(1, PAGADOR, (BENEFICIARIO,), (), ())
    texto = montar_retorno(dados, [pagamento(rejeitado=True)], sequencia=1)
    assert pos(texto.split("\r\n")[2], 231, 240).rstrip() in CODIGOS_REJEICAO


@pytest.mark.parametrize("nome", list(REGISTROS))
def test_layout_cobre_as_240_posicoes_sem_buracos(nome):
    esperado = 1
    for campo in REGISTROS[nome]:
        assert campo.inicio == esperado
        esperado = campo.fim + 1
    assert esperado == 241


@pytest.mark.parametrize(
    "valores",
    [
        {"seu_numero": "X" * 21},
        {"codigo_barras": "12A"},
        {"campo_que_nao_existe": "1"},
        {"seu_numero": "AÇÃO"},
    ],
)
def test_layout_recusa_valor_que_nao_cabe(valores):
    with pytest.raises(LayoutInvalido):
        montar_linha("segmento_j", valores)


def test_arquivos_trazem_todos_os_pagamentos(tmp_path):
    dados = gerar(2026)
    gravar_retornos(dados, tmp_path / "a")
    gravar_retornos(gerar(2026), tmp_path / "b")
    arquivos = sorted((tmp_path / "a").iterdir())
    assert len(arquivos) >= 12

    lidos = {}
    for arquivo in arquivos:
        conteudo = arquivo.read_bytes()
        assert conteudo == (tmp_path / "b" / arquivo.name).read_bytes()
        linhas = conteudo.decode("ascii").removesuffix("\r\n").split("\r\n")
        assert {len(linha) for linha in linhas} == {240}
        segmentos = [x for x in linhas if pos(x, 8, 8) == "3" and pos(x, 15, 15) == "0"]
        assert int(pos(linhas[-2], 18, 23)) == len(linhas) - 2
        assert int(pos(linhas[-2], 24, 41)) == sum(int(pos(x, 153, 167)) for x in segmentos)
        assert int(pos(linhas[-1], 24, 29)) == len(linhas)
        for x in segmentos:
            lidos[pos(x, 183, 202).rstrip()] = x

    assert len(lidos) == len(dados.pagamentos) == 485
    for p in dados.pagamentos:
        linha = lidos[p.seu_numero]
        assert pos(linha, 18, 61) == p.codigo_barras
        assert Decimal(pos(linha, 153, 167)) / 100 == p.valor_pago
        assert (pos(linha, 231, 232) == "00") != p.rejeitado
    assert Counter(p.rejeitado for p in dados.pagamentos)[True] == 12


def test_segmento_z_vem_depois_de_cada_pagamento_confirmado():
    dados = Dados(1, PAGADOR, (BENEFICIARIO,), (), ())
    rejeitado = pagamento(id=2, seu_numero="CP202600002", rejeitado=True)
    texto = montar_retorno(dados, [pagamento(), rejeitado], sequencia=2, com_autenticacao=True)
    linhas = texto.removesuffix("\r\n").split("\r\n")

    assert {len(linha) for linha in linhas} == {240}
    detalhes = [linha for linha in linhas if pos(linha, 8, 8) == "3"]
    assert "".join(pos(linha, 14, 14) for linha in detalhes) == "JJZJJ"
    assert [pos(linha, 9, 13) for linha in detalhes] == [f"{n:05d}" for n in range(1, 6)]
    assert pos(linhas[-2], 18, 23) == "000007"
    assert pos(linhas[-1], 24, 29) == "000009"

    z = detalhes[2]
    assert pos(z, 15, 78).strip() == ""
    assert pos(z, 79, 103).startswith("FICTICIO")
    assert pos(z, 104, 230).strip() == ""
    assert pos(z, 231, 240) == "00".ljust(10)


def test_so_parte_dos_retornos_traz_o_segmento_z(tmp_path):
    gravar_retornos(gerar(2026), tmp_path)
    com_z = [
        any(pos(linha, 8, 8) + pos(linha, 14, 14) == "3Z" for linha in texto.split("\n"))
        for texto in (a.read_text("ascii") for a in sorted(tmp_path.iterdir()))
    ]
    assert com_z == [n % 2 == 0 for n in range(1, 14)]
