import csv
from datetime import date
from decimal import Decimal

import pytest

from apps.boletos.codigos import codigo_para_linha, montar_codigo_barras
from apps.boletos.models import Boleto
from apps.categorizacao.categorizadores import Resposta, Simulado
from apps.categorizacao.models import Categorizacao
from apps.categorizacao.servico import categorizar
from apps.conciliacao.servico import conciliar
from apps.financeiro.models import CategoriaContabil, ContaAPagar
from avaliacao import coleta
from avaliacao.__main__ import main
from avaliacao.gabarito import Caso, ler_gabarito
from avaliacao.medidas import (
    Decisao,
    Leitura,
    com_limite,
    medir_categorias,
    medir_conciliacao,
    medir_leitura,
    separar_periodos,
)
from tests.test_conciliacao import codigo, criar_conta, importar, pagamento


def caso(conta, situacao="conciliado", categoria="3.02", vaga=False):
    return Caso(conta, f"{conta}.pdf", f"CP{conta}", codigo(conta), situacao, categoria, vaga)


def leitura(numero, metodo="texto", lido=True, **mudancas):
    campos = {
        "linha_digitavel": codigo_para_linha(codigo(numero)),
        "valor": Decimal("100.00"),
        "vencimento": date(2026, 3, 10),
        "seu_numero": f"CP{numero}",
    }
    return Leitura(metodo, lido, **(campos | mudancas))


# Medidas, com exemplos pequenos calculados à mão


def test_leitura_separa_certos_revisao_e_erros_sem_aviso():
    casos = [caso(numero) for numero in range(1, 6)]
    leituras = {
        "1.pdf": leitura(1),
        "2.pdf": leitura(2, valor=Decimal("100.01")),  # aceito com o valor errado
        "3.pdf": leitura(3, "ocr", lido=False),
        "4.pdf": leitura(4, "ocr"),
    }  # o 5 nem foi processado

    medida = medir_leitura(casos, leituras)

    assert (medida["texto"].certos, medida["texto"].total) == (1, 2)
    assert medida["texto"].erros_sem_aviso == ["2.pdf"]
    assert (medida["ocr"].certos, medida["ocr"].em_revisao) == (1, 1)
    assert medida["não processado"].total == 1


def test_conciliacao_conta_acertos_e_erros_sem_aviso():
    extra = Caso(None, "", "X9", codigo(9), "sem_correspondencia", "", False)
    casos = [caso(1), caso(2, "rejeitado"), caso(3, "em_aberto"), caso(4), extra]
    obtidas = {
        1: ["conciliado"],
        2: ["conciliado"],  # o pior erro: tratado como certo
        3: ["em_revisao"],  # diferente, mas uma pessoa vai ver
        codigo(9): ["sem_correspondencia"],
    }  # a conta 4 ficou sem resultado

    medida = medir_conciliacao(casos, obtidas)

    assert (medida.certos, medida.total) == (2, 5)
    assert medida.erros_sem_aviso == ["conta 2"]
    assert medida.diferentes == [
        ("conta 2", "rejeitado", "conciliado"),
        ("conta 3", "em_aberto", "em_revisao"),
        ("conta 4", "conciliado", "sem resultado"),
    ]


def test_decisao_a_mais_na_mesma_conta_ou_fora_do_gabarito_e_erro():
    medida = medir_conciliacao([caso(1)], {1: ["conciliado", "conciliado"], "sobra": ["rejeitado"]})

    assert medida.certos == 0
    assert ("pagamento sobra", "fora do gabarito", "rejeitado") in medida.diferentes


def test_categorias_contam_acerto_revisao_e_erro_sem_aviso():
    casos = [caso(1), caso(2), caso(3), caso(4, vaga=True), caso(5, vaga=True), caso(6)]
    decisoes = {
        1: Decisao("3.02", True, Decimal("0.95")),
        2: Decisao("3.03", True, Decimal("0.90")),  # errada e aprovada
        3: Decisao("3.02", False, Decimal("0.40")),  # certa, mas revisada
        4: Decisao(None, False, Decimal("0")),
        5: Decisao("3.02", True, Decimal("0.95")),  # vaga que não foi para revisão
    }

    medida = medir_categorias(casos, decisoes)

    assert (medida.total, medida.respondidas, medida.certas) == (6, 5, 3)
    assert medida.em_revisao == 2
    assert medida.erros_sem_aviso == [2]
    assert (medida.vagas, medida.vagas_em_revisao) == (2, 1)


def test_limite_muda_so_quem_e_aprovado():
    decisoes = {
        1: Decisao("3.02", True, Decimal("0.80")),
        2: Decisao("3.02", False, Decimal("0.95")),
        3: Decisao(None, False, Decimal("0.99")),  # sem categoria nunca é aprovada
    }

    novas = com_limite(decisoes, Decimal("0.95"))

    assert [novas[n].aprovada for n in (1, 2, 3)] == [False, True, False]


def test_periodos_separam_agosto_de_setembro():
    vencimentos = {1: date(2026, 8, 31), 2: date(2026, 9, 1)}

    desenvolvimento, teste = separar_periodos([caso(1), caso(2)], vencimentos)

    assert [c.conta for c in desenvolvimento] == [1]
    assert [c.conta for c in teste] == [2]


# Do banco ao relatório


CAMPOS = [
    "conta_id",
    "boleto",
    "seu_numero",
    "codigo_barras",
    "situacao_correta",
    "categoria_correta",
    "revisar_categoria",
]


@pytest.fixture
def pasta(tmp_path):
    linhas = [
        [1, "1.pdf", "CP1", codigo(1), "conciliado", "3.02", "nao"],
        [2, "2.pdf", "CP2", codigo(2), "em_aberto", "3.02", "sim"],
        ["", "", "X9", codigo(9), "sem_correspondencia", "", "nao"],
    ]
    (tmp_path / "gabarito").mkdir()
    with (tmp_path / "gabarito/gabarito.csv").open("w", encoding="utf-8", newline="") as arquivo:
        csv.writer(arquivo).writerows([CAMPOS, *linhas])
    return tmp_path


@pytest.fixture
def sistema(db):
    CategoriaContabil.objects.create(codigo="3.02", nome="Energia elétrica")
    CategoriaContabil.objects.create(codigo="3.03", nome="Água e esgoto")
    for numero in (1, 2):
        criar_conta(numero)
        Boleto.objects.filter(conta__codigo=numero).update(
            valor=Decimal("100.00"), vencimento=date(2026, 3, 10), seu_numero=f"CP{numero}"
        )
    importar(pagamento(1), pagamento(9))
    conciliar()


def sugerir(categoria, confianca=0.95, versao="1"):
    texto = f'{{"categoria": "{categoria}", "confianca": {confianca}, "justificativa": ""}}'
    simulado = Simulado(lambda p: Resposta(texto, 400, 50, duracao_ms=900), versao=versao)
    categorizar(simulado)
    # O relatório ignora a versão simulada, então a sugestão vira de um modelo de verdade.
    Categorizacao.objects.filter(origem="simulado").update(origem="modelo", modelo="modelo-x")


def test_gabarito_e_lido(pasta):
    casos = ler_gabarito(pasta / "gabarito/gabarito.csv")

    assert [c.conta for c in casos] == [1, 2, None]
    assert [c.vaga for c in casos] == [False, True, False]


def test_relatorio_mostra_as_medidas_e_os_erros(sistema, pasta):
    sugerir("3.03")
    saida = pasta / "relatorio.md"

    main(["--dados", str(pasta), "--saida", str(saida)])

    texto = saida.read_text(encoding="utf-8")
    assert "3 de 3" in texto  # conciliação
    assert "2 de 2" in texto  # leitura
    assert "modelo-x" in texto
    assert "Erros sem aviso" in texto
    assert "sintéticos" in texto
    assert "0,9 s" in texto
    primeira = texto
    main(["--dados", str(pasta), "--saida", str(saida)])
    assert saida.read_text(encoding="utf-8") == primeira  # o mesmo banco gera o mesmo texto


def test_avaliacao_mede_o_sistema_e_nao_a_correcao_da_pessoa(sistema, django_user_model):
    sugerir("3.03")
    from apps.categorizacao.servico import registrar_decisao_humana

    conta = ContaAPagar.objects.get(codigo=1)
    certa = CategoriaContabil.objects.get(codigo="3.02")
    ana = django_user_model.objects.create_user("ana")
    registrar_decisao_humana(conta, certa, ana, "", conta.categorizacoes.get(atual=True).pk)

    [versao] = coleta.versoes()

    assert versao.decisoes[1].categoria == "3.03"


def test_uso_nao_conta_a_mesma_resposta_duas_vezes(sistema, settings):
    texto = '{"categoria": "3.02", "confianca": 0.9, "justificativa": ""}'
    simulado = Simulado(lambda p: Resposta(texto, 400, 50, duracao_ms=900))
    categorizar(simulado)
    settings.CATEGORIZACAO_LIMITE = "0.95"
    categorizar(simulado)
    Categorizacao.objects.filter(origem="simulado").update(origem="modelo", modelo="modelo-x")

    [versao] = coleta.versoes()

    assert (versao.chamadas, versao.tokens_entrada, versao.tokens_saida) == (2, 800, 100)
    assert versao.limite == Decimal("0.95")


def test_sem_gabarito_ou_sem_dados_o_comando_explica(db, tmp_path):
    with pytest.raises(SystemExit, match="gerador"):
        main(["--dados", str(tmp_path)])


def test_valor_do_codigo_confere_com_o_exemplo():
    """Protege os exemplos deste arquivo contra uma mudança em codigo()."""
    assert codigo(1) == montar_codigo_barras(
        "999", date(2026, 3, 10), Decimal("100.00"), f"{1:025d}"
    )
