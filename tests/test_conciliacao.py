from collections import Counter
from dataclasses import replace
from datetime import date
from decimal import Decimal
from hashlib import sha256

import pytest
from django.core.management import CommandError, call_command

from apps.boletos.codigos import codigo_para_linha, montar_codigo_barras
from apps.boletos.models import Boleto
from apps.cnab.models import ArquivoRetorno, PagamentoRetorno
from apps.cnab.servico import importar_retorno
from apps.conciliacao.models import Conciliacao
from apps.conciliacao.servico import conciliar
from apps.financeiro.models import ContaAPagar, Fornecedor
from gerador.arquivos import gravar_csvs
from gerador.dados import Dados, Empresa, Pagamento, Situacao, gerar
from gerador.retorno import gravar_retornos, montar_retorno

pytestmark = pytest.mark.django_db

S = Conciliacao.Situacao
EMPRESA = Empresa(0, "Pagadora Exemplo", "11222333000100", "")
BENEFICIARIO = Empresa(1, "Zumbrelix", "44555666000100", "")
DADOS = Dados(1, EMPRESA, (BENEFICIARIO,), (), ())
VENCIMENTO = date(2026, 3, 10)


def codigo(numero, valor="100.00"):
    return montar_codigo_barras("999", VENCIMENTO, Decimal(valor), f"{numero:025d}")


def criar_conta(numero, codigo_barras=None, situacao="lido", valor="100.00"):
    fornecedor, _ = Fornecedor.objects.get_or_create(
        codigo=1, defaults={"nome": "Zumbrelix", "cnpj": BENEFICIARIO.cnpj}
    )
    conta = ContaAPagar.objects.create(
        codigo=numero,
        fornecedor=fornecedor,
        descricao="Teste",
        valor=Decimal(valor),
        vencimento=VENCIMENTO,
        seu_numero=f"CP{numero}",
    )
    codigo_barras = codigo_barras or codigo(numero)
    Boleto.objects.create(
        arquivo=f"{numero}.pdf",
        hash_sha256=sha256(str(numero).encode()).hexdigest(),
        metodo="texto",
        situacao=situacao,
        codigo_barras=codigo_barras,
        linha_digitavel=codigo_para_linha(codigo_barras),
        conta=conta,
    )
    return conta


def pagamento(numero, **mudancas):
    base = Pagamento(
        id=numero,
        conta_id=numero,
        seu_numero=f"CP{numero}",
        codigo_barras=codigo(numero),
        beneficiario=BENEFICIARIO,
        valor_titulo=Decimal("100.00"),
        desconto=Decimal("0.00"),
        acrescimo=Decimal("0.00"),
        vencimento=VENCIMENTO,
        data_pagamento=VENCIMENTO,
        rejeitado=False,
    )
    return replace(base, **mudancas)


def importar(*pagamentos, sequencia=1, ocorrencia=None):
    texto = montar_retorno(DADOS, pagamentos, sequencia)
    if ocorrencia:
        linhas = texto.split("\r\n")
        linhas[2] = linhas[2][:230] + ocorrencia.ljust(10)
        texto = "\r\n".join(linhas)
    return importar_retorno(f"{sequencia}.ret", texto.encode())


def atual(seu_numero):
    return Conciliacao.objects.get(atual=True, pagamento__seu_numero=seu_numero)


# Uma situação por teste, na ordem das regras


def test_conciliado():
    conta = criar_conta(1)
    importar(pagamento(1))
    conciliar()

    decisao = atual("CP1")
    assert (decisao.situacao, decisao.conta, decisao.motivos) == (S.CONCILIADO, conta, [])
    assert decisao.regra


def test_rejeitado_mostra_o_motivo_do_banco():
    conta = criar_conta(1)
    importar(pagamento(1), ocorrencia="01")
    conciliar()

    decisao = atual("CP1")
    assert (decisao.situacao, decisao.conta) == (S.REJEITADO, conta)
    assert "Insuficiência de fundos" in decisao.motivos[0]


def test_conta_pelo_codigo_de_barras_quando_o_seu_numero_nao_existe():
    conta = criar_conta(1)
    importar(pagamento(1, seu_numero="OUTRO"))
    conciliar()
    decisao = atual("OUTRO")
    assert (decisao.situacao, decisao.conta) == (S.CONCILIADO, conta)
    assert "código de barras" in decisao.criterio


def test_sem_correspondencia():
    criar_conta(1)
    importar(pagamento(2))
    conciliar()
    assert atual("CP2").situacao == S.SEM_CORRESPONDENCIA
    assert atual("CP2").conta is None


def test_duas_contas_com_o_mesmo_codigo_de_barras():
    criar_conta(1)
    criar_conta(2, codigo_barras=codigo(1))
    importar(pagamento(1), pagamento(2, codigo_barras=codigo(1)))
    conciliar()
    assert atual("CP1").situacao == atual("CP2").situacao == S.DUPLICIDADE
    assert "CP2" in atual("CP1").motivos[0]


def test_codigo_repetido_e_seu_numero_desconhecido_nao_escolhe_a_conta():
    criar_conta(1)
    criar_conta(2, codigo_barras=codigo(1))
    importar(pagamento(1, seu_numero="OUTRO"))
    conciliar()
    assert atual("OUTRO").situacao == S.DUPLICIDADE
    assert atual("OUTRO").conta is None


def test_segundo_pagamento_torna_o_primeiro_suspeito_e_guarda_o_historico():
    criar_conta(1)
    importar(pagamento(1), sequencia=1)
    conciliar()
    assert atual("CP1").situacao == S.CONCILIADO

    importar(pagamento(1), sequencia=2)
    conciliar()
    decisoes = Conciliacao.objects.filter(atual=True, pagamento__seu_numero="CP1")
    assert [d.situacao for d in decisoes] == [S.DUPLICIDADE] * 2

    antiga = Conciliacao.objects.get(atual=False)
    assert antiga.situacao == S.CONCILIADO
    assert antiga.substituida_em is not None


def test_mesmo_boleto_pago_com_seu_numero_de_outra_conta():
    criar_conta(1)
    criar_conta(2)
    importar(pagamento(1), pagamento(2, codigo_barras=codigo(1)))
    conciliar()
    assert atual("CP1").situacao == atual("CP2").situacao == S.DUPLICIDADE


def test_rejeitado_nao_conta_como_pagamento_feito():
    criar_conta(1)
    importar(pagamento(1), sequencia=1, ocorrencia="01")
    importar(pagamento(1), sequencia=2)
    conciliar()
    situacoes = Conciliacao.objects.filter(atual=True).values_list("situacao", flat=True)
    assert sorted(situacoes) == [S.CONCILIADO, S.REJEITADO]


def test_divergencia_de_boleto():
    criar_conta(1)
    importar(pagamento(1, codigo_barras=codigo(9)))
    conciliar()
    assert atual("CP1").situacao == S.DIVERGENCIA_BOLETO


@pytest.mark.parametrize(
    ("campo", "diferenca"), [("acrescimo", Decimal("0.01")), ("desconto", Decimal("-0.01"))]
)
def test_divergencia_de_valor_mostra_a_diferenca(campo, diferenca):
    criar_conta(1)
    importar(pagamento(1, **{campo: Decimal("0.01")}))
    conciliar()
    assert atual("CP1").situacao == S.DIVERGENCIA_VALOR
    assert atual("CP1").diferenca == diferenca


def test_atraso_com_valor_igual_nao_e_divergencia():
    criar_conta(1)
    importar(pagamento(1, data_pagamento=date(2026, 3, 30)))
    conciliar()
    assert atual("CP1").situacao == S.CONCILIADO


def test_boleto_em_revisao_nao_concilia():
    criar_conta(1, situacao="revisao")
    importar(pagamento(1))
    conciliar()
    assert atual("CP1").situacao == S.EM_REVISAO
    assert "boleto" in atual("CP1").motivos[0]


@pytest.mark.parametrize("ocorrencia", ["BD", "03", "QQ", "00ZA"])
def test_codigo_que_nao_confirma_nem_rejeita_vai_para_revisao(ocorrencia):
    criar_conta(1)
    importar(pagamento(1), ocorrencia=ocorrencia)
    conciliar()
    assert atual("CP1").situacao == S.EM_REVISAO


def test_em_aberto_ate_o_pagamento_chegar():
    conta = criar_conta(1)
    conciliar()
    aberta = Conciliacao.objects.get(atual=True)
    assert (aberta.situacao, aberta.conta, aberta.pagamento) == (S.EM_ABERTO, conta, None)

    importar(pagamento(1))
    conciliar()
    assert Conciliacao.objects.get(atual=True).situacao == S.CONCILIADO
    assert Conciliacao.objects.filter(atual=False).count() == 1


def test_todos_os_motivos_aparecem():
    criar_conta(1)
    importar(pagamento(1, codigo_barras=codigo(9), acrescimo=Decimal("5.00")))
    conciliar()
    assert atual("CP1").situacao == S.DIVERGENCIA_BOLETO
    assert len(atual("CP1").motivos) == 2


# Repetição e arquivos


def test_repetir_nao_duplica():
    criar_conta(1)
    primeiro, novo = importar(pagamento(1))
    segundo, repetido = importar(pagamento(1))
    assert (novo, repetido) == (True, False)
    assert primeiro == segundo

    assert conciliar().alteradas == 1
    assert conciliar().alteradas == 0
    assert Conciliacao.objects.count() == PagamentoRetorno.objects.count() == 1


def test_comando_importa_os_validos_e_aponta_os_recusados(tmp_path, capsys):
    bom = montar_retorno(DADOS, [pagamento(1)], 1)
    (tmp_path / "a.ret").write_bytes(bom[:-3].encode())
    (tmp_path / "b.ret").write_bytes(bom.encode())
    with pytest.raises(CommandError, match="1 arquivo recusado"):
        call_command("importar_retornos", tmp_path)

    assert "a.ret recusado" in capsys.readouterr().out
    assert [a.nome_arquivo for a in ArquivoRetorno.objects.all()] == ["b.ret"]


def test_telas_do_admin_sao_somente_leitura(admin_client):
    criar_conta(1)
    importar(pagamento(1))
    conciliar()
    for endereco, modelo in [
        ("cnab/arquivoretorno", ArquivoRetorno),
        ("cnab/pagamentoretorno", PagamentoRetorno),
        ("conciliacao/conciliacao", Conciliacao),
    ]:
        base = f"/admin/{endereco}/"
        pk = modelo.objects.first().pk
        assert admin_client.get(base, {"q": "a"}).status_code == 200
        assert admin_client.get(f"{base}{pk}/change/").status_code == 200
        assert admin_client.post(f"{base}{pk}/delete/", {"post": "yes"}).status_code == 403


# Os 500 casos, em duas ordens de importação


@pytest.mark.parametrize("ao_contrario", [False, True])
def test_situacao_de_todas_as_contas(tmp_path, ao_contrario):
    dados = gerar(2026)
    gravar_csvs(dados, tmp_path)
    call_command("importar_csvs", tmp_path, verbosity=0)
    contas = ContaAPagar.objects.in_bulk(field_name="codigo")
    Boleto.objects.bulk_create(
        Boleto(
            arquivo=c.boleto,
            hash_sha256=sha256(c.boleto.encode()).hexdigest(),
            metodo="texto",
            situacao="lido",
            codigo_barras=c.codigo_barras,
            conta=contas[c.id],
        )
        for c in dados.contas
    )
    gravar_retornos(dados, tmp_path / "retorno")
    arquivos = sorted((tmp_path / "retorno").iterdir(), reverse=ao_contrario)
    for arquivo in arquivos:
        importar_retorno(arquivo.name, arquivo.read_bytes())
        if ao_contrario:
            conciliar()  # concilia aos poucos, para testar as mudanças de situação
    conciliar()

    atuais = Conciliacao.objects.filter(atual=True).select_related("conta")
    obtido = {d.conta.codigo: d.situacao for d in atuais if d.conta}
    assert obtido == {c.id: c.situacao.value for c in dados.contas}
    assert Counter(d.situacao for d in atuais if not d.conta) == {
        Situacao.SEM_CORRESPONDENCIA.value: 10
    }
