"""A consulta ao histórico é a comparação simples: repete o que já foi decidido para a frase."""

from avaliacao.consulta import Exemplo, consultar, frase

LUZ = Exemplo("Voltz", "Conta de luz, mar/2026", "3.02")
LUZ_DE_NOVO = Exemplo("Voltz", "Conta de luz, mai/2026", "3.02")
NOTA_DE_LUZ = Exemplo("Voltz", "NF 1200", "3.02")
NOTA_DE_PAPEL = Exemplo("Papelix", "NF 33", "3.05")


def test_mes_e_numero_nao_mudam_a_frase():
    assert frase("Conta de luz, mar/2026") == frase("CONTA DE LUZ, set/2026")
    assert frase("Medidor 123") == frase("Medidor 98765")
    assert frase("Conta de luz") != frase("Conta de água")


def test_frase_conhecida_com_uma_categoria_e_aprovada():
    decisao = consultar([LUZ, LUZ_DE_NOVO], "Outro", "Conta de luz, out/2026")
    assert (decisao.categoria, decisao.aprovada) == ("3.02", True)


def test_frase_com_mais_de_uma_categoria_vai_para_revisao():
    historico = [NOTA_DE_LUZ, NOTA_DE_PAPEL, NOTA_DE_PAPEL]
    decisao = consultar(historico, "Voltz", "NF 77")
    assert (decisao.categoria, decisao.aprovada) == ("3.05", False)


def test_empate_nao_depende_da_ordem_do_historico():
    ida = consultar([NOTA_DE_LUZ, NOTA_DE_PAPEL], "Voltz", "NF 77")
    volta = consultar([NOTA_DE_PAPEL, NOTA_DE_LUZ], "Voltz", "NF 77")
    assert ida == volta


def test_frase_nova_usa_o_fornecedor_e_vai_para_revisao():
    decisao = consultar([LUZ, NOTA_DE_PAPEL], "Voltz", "Demanda contratada")
    assert (decisao.categoria, decisao.aprovada) == ("3.02", False)


def test_sem_frase_nem_fornecedor_conhecido_nao_sugere():
    decisao = consultar([LUZ], "Desconhecido", "Serviço diverso")
    assert (decisao.categoria, decisao.aprovada) == (None, False)
