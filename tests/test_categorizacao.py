import json
from datetime import date
from decimal import Decimal

import pytest
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction

from apps.categorizacao.categorizadores import FalhaDoModelo, LimiteDeUso, Resposta, Simulado
from apps.categorizacao.models import Categorizacao
from apps.categorizacao.servico import (
    DecisaoDesatualizada,
    categorizar,
    registrar_decisao_humana,
)
from apps.financeiro.models import CategoriaContabil, ContaAPagar, Fornecedor

pytestmark = pytest.mark.django_db

Origem = Categorizacao.Origem
Situacao = Categorizacao.Situacao


def texto(categoria="3.02", confianca=0.95):
    return json.dumps({"categoria": categoria, "confianca": confianca, "justificativa": "Teste"})


@pytest.fixture
def contas():
    CategoriaContabil.objects.create(codigo="3.02", nome="Energia elétrica")
    CategoriaContabil.objects.create(codigo="3.03", nome="Água e esgoto")
    fornecedor = Fornecedor.objects.create(codigo=1, nome="Zumbrelix", cnpj="44555666000100")
    return [
        ContaAPagar.objects.create(
            codigo=numero,
            fornecedor=fornecedor,
            descricao=f"Conta {numero}",
            valor=Decimal("100.00"),
            vencimento=date(2026, 1, numero),
            seu_numero=f"CP{numero}",
        )
        for numero in range(1, 6)
    ]


def atual(conta):
    return Categorizacao.objects.get(conta=conta, atual=True)


def test_sugestao_confiante_e_aceita_com_rastro(contas):
    simulado = Simulado(lambda pedido: Resposta(texto(), 700, 60, duracao_ms=850))
    resumo = categorizar(simulado)

    assert (resumo.aprovadas, resumo.em_revisao) == (5, 0)
    decisao = atual(contas[0])
    assert decisao.situacao == Situacao.APROVADA
    assert decisao.categoria.codigo == "3.02"
    assert (decisao.origem, decisao.modelo, decisao.versao) == (Origem.SIMULADO, "simulado", "1")
    assert (decisao.confianca, decisao.limite) == (Decimal("0.95"), Decimal("0.80"))
    assert (decisao.tokens_entrada, decisao.tokens_saida) == (700, 60)
    assert decisao.duracao_ms == 850
    assert decisao.criada_em and decisao.usuario is None


@pytest.mark.parametrize(
    ("resposta", "motivo"),
    [
        (Resposta(texto(confianca=0.5)), "abaixo do limite"),
        (Resposta(texto("9.99")), "não existe"),
        (Resposta("quebrado"), "JSON"),
        (Resposta("", problema="o modelo recusou o pedido"), "recusou"),
    ],
)
def test_duvida_vai_para_revisao_com_o_motivo(contas, resposta, motivo):
    categorizar(Simulado(lambda pedido: resposta), quantidade=1)

    decisao = atual(contas[0])
    assert decisao.situacao == Situacao.REVISAO
    assert motivo in " ".join(decisao.motivos)


def test_rodar_de_novo_nao_repete_nem_cobra(contas):
    chamadas = []
    simulado = Simulado(lambda pedido: chamadas.append(pedido) or Resposta(texto()))

    categorizar(simulado, quantidade=2)
    categorizar(simulado)
    resumo = categorizar(simulado)

    assert len(chamadas) == 5
    assert resumo.processadas == 0
    assert Categorizacao.objects.count() == 5


def test_versao_nova_guarda_a_sugestao_anterior(contas):
    categorizar(Simulado(lambda pedido: Resposta(texto("3.02"))))
    categorizar(Simulado(lambda pedido: Resposta(texto("3.03")), versao="2"))

    antiga, nova = Categorizacao.objects.filter(conta=contas[0]).order_by("id")
    assert (antiga.atual, nova.atual) == (False, True)
    assert antiga.categoria.codigo == "3.02"
    assert antiga.substituida_em


def test_limite_novo_reavalia_sem_chamar_o_modelo_de_novo(contas, settings):
    chamadas = []
    simulado = Simulado(lambda p: chamadas.append(1) or Resposta(texto(confianca=0.9), 700, 60))
    categorizar(simulado)
    settings.CATEGORIZACAO_LIMITE = "0.95"

    resumo = categorizar(simulado)

    assert (len(chamadas), resumo.reavaliadas, resumo.processadas) == (5, 5, 0)
    antiga, nova = Categorizacao.objects.filter(conta=contas[0]).order_by("id")
    assert (antiga.situacao, antiga.atual) == (Situacao.APROVADA, False)
    assert (nova.situacao, nova.atual) == (Situacao.REVISAO, True)
    assert nova.motivos == ["confiança 0,90 abaixo do limite 0,95"]
    assert (nova.limite, nova.categoria) == (Decimal("0.95"), antiga.categoria)
    assert nova.tokens_entrada == 0  # nada foi cobrado de novo
    assert categorizar(simulado).reavaliadas == 0

    settings.CATEGORIZACAO_LIMITE = "0.80"
    categorizar(simulado)
    assert atual(contas[0]).situacao == Situacao.APROVADA
    assert atual(contas[0]).motivos == []


def test_limite_novo_nao_mexe_na_decisao_de_uma_pessoa(contas, settings, django_user_model):
    pessoa = django_user_model.objects.create_user("ana")
    simulado = Simulado(lambda p: Resposta(texto(confianca=0.9)))
    categorizar(simulado)
    agua = CategoriaContabil.objects.get(codigo="3.03")
    registrar_decisao_humana(contas[0], agua, pessoa, "", atual(contas[0]).pk)
    settings.CATEGORIZACAO_LIMITE = "0.95"

    assert categorizar(simulado).reavaliadas == 4
    assert atual(contas[0]).usuario == pessoa


def fora_do_ar(pedido):
    raise FalhaDoModelo("sem conexão com a API")


def test_api_fora_do_ar_manda_para_revisao_e_para_de_insistir(contas):
    chamadas = []
    resumo = categorizar(Simulado(lambda pedido: chamadas.append(1) or fora_do_ar(pedido)))

    assert len(chamadas) == 3
    assert resumo.interrompida
    assert atual(contas[0]).situacao == Situacao.REVISAO
    assert "sem conexão com a API" in atual(contas[0]).motivos[0]


def test_limite_de_uso_para_na_hora_e_continua_depois(contas):
    chamadas = []

    def responder(pedido):
        chamadas.append(1)
        if len(chamadas) == 3:
            raise LimiteDeUso("limite de uso atingido")
        return Resposta(texto())

    resumo = categorizar(Simulado(responder))
    assert (len(chamadas), resumo.aprovadas, resumo.interrompida) == (3, 2, True)
    assert atual(contas[2]).motivos == ["limite de uso atingido"]

    resumo = categorizar(Simulado(responder))  # no dia seguinte, só o que faltou
    assert (len(chamadas), resumo.aprovadas) == (6, 3)


def test_falha_e_tentada_de_novo_sem_encher_o_historico(contas):
    categorizar(Simulado(fora_do_ar))
    categorizar(Simulado(fora_do_ar))
    assert Categorizacao.objects.filter(conta=contas[0]).count() == 1

    categorizar(Simulado(lambda pedido: Resposta(texto())))
    assert all(atual(conta).situacao == Situacao.APROVADA for conta in contas)


def test_falha_nao_substitui_sugestao_boa(contas):
    categorizar(Simulado(lambda pedido: Resposta(texto())))
    categorizar(Simulado(fora_do_ar, versao="2"))

    assert atual(contas[0]).situacao == Situacao.APROVADA


def test_pessoa_corrige_e_a_sugestao_continua_no_historico(contas, django_user_model):
    pessoa = django_user_model.objects.create_user("ana")
    categorizar(Simulado(lambda pedido: Resposta(texto(confianca=0.4))))
    sugestao = atual(contas[0])
    agua = CategoriaContabil.objects.get(codigo="3.03")

    decisao = registrar_decisao_humana(contas[0], agua, pessoa, "é água", sugestao.pk)

    assert (decisao.origem, decisao.usuario) == (Origem.PESSOA, pessoa)
    assert decisao.situacao == Situacao.APROVADA
    sugestao.refresh_from_db()
    assert not sugestao.atual
    assert sugestao.categoria.codigo == "3.02"


def test_decisao_humana_nunca_e_sobrescrita(contas, django_user_model):
    pessoa = django_user_model.objects.create_user("ana")
    agua = CategoriaContabil.objects.get(codigo="3.03")
    registrar_decisao_humana(contas[0], agua, pessoa, "", None)
    chamadas = []

    categorizar(Simulado(lambda p: chamadas.append(p.descricao) or Resposta(texto()), versao="2"))

    assert "Conta 1" not in chamadas
    assert atual(contas[0]).usuario == pessoa


def test_pessoa_decide_enquanto_o_modelo_responde(contas, django_user_model):
    pessoa = django_user_model.objects.create_user("ana")
    agua = CategoriaContabil.objects.get(codigo="3.03")

    def responder(pedido):
        registrar_decisao_humana(contas[0], agua, pessoa, "", None)
        return Resposta(texto(), 700, 60)

    categorizar(Simulado(responder), quantidade=1)

    assert atual(contas[0]).usuario == pessoa
    # A resposta foi paga, então fica no histórico.
    assert Categorizacao.objects.get(conta=contas[0], atual=False).tokens_entrada == 700


def test_duas_pessoas_ao_mesmo_tempo_nao_se_atropelam(contas, django_user_model):
    ana = django_user_model.objects.create_user("ana")
    beto = django_user_model.objects.create_user("beto")
    luz, agua = CategoriaContabil.objects.order_by("codigo")
    registrar_decisao_humana(contas[0], luz, ana, "", None)

    with pytest.raises(DecisaoDesatualizada):
        registrar_decisao_humana(contas[0], agua, beto, "", None)

    assert atual(contas[0]).usuario == ana


@pytest.mark.parametrize(
    "campos",
    [
        {"origem": "pessoa", "situacao": "aprovada"},  # sem dizer quem
        {"origem": "modelo", "situacao": "aprovada", "categoria": None},
    ],
)
def test_banco_recusa_decisao_sem_autor_ou_sem_categoria(contas, campos):
    base = {"conta": contas[0], "categoria": CategoriaContabil.objects.first()}

    with pytest.raises(IntegrityError), transaction.atomic():
        Categorizacao.objects.create(**(base | campos))


def test_comando_processa_10_por_padrao_e_mostra_o_uso(contas, settings, capsys):
    call_command("categorizar", quantidade=2)
    assert Categorizacao.objects.count() == 2
    call_command("categorizar", todas=True)
    assert Categorizacao.objects.count() == 5
    assert "tokens" in capsys.readouterr().out


def test_comando_exige_dados_e_configuracao(contas, settings):
    settings.CATEGORIZADOR = "gemini"
    with pytest.raises(CommandError, match="GEMINI_API_KEY"):
        call_command("categorizar")
    settings.CATEGORIZADOR = "simulado"
    CategoriaContabil.objects.all().delete()
    with pytest.raises(CommandError, match="importar_csvs"):
        call_command("categorizar")
