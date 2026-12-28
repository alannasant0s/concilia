import json
from decimal import Decimal

import anthropic
import httpx2
import pytest

from apps.categorizacao.categorizadores import (
    ConfiguracaoInvalida,
    FalhaDoModelo,
    ModeloDeLinguagem,
    PalavrasChave,
    Pedido,
    Simulado,
    criar_categorizador,
)
from apps.categorizacao.validacao import interpretar
from gerador.catalogo import CATEGORIAS

PLANO = tuple((codigo, categoria.nome) for codigo, categoria in CATEGORIAS.items())
CODIGOS = {codigo for codigo, _ in PLANO}
LIMITE = Decimal("0.80")


def pedido(descricao, fornecedor="Zumbrelix"):
    return Pedido(fornecedor, descricao, Decimal("350.10"), PLANO)


def resposta(**mudancas):
    dados = {"categoria": "3.02", "confianca": 0.91, "justificativa": "Conta de luz"}
    return json.dumps(dados | mudancas)


# Validação da resposta


def test_resposta_correta_e_aceita():
    sugestao = interpretar(resposta(), CODIGOS, LIMITE)

    assert sugestao.categoria == "3.02"
    assert sugestao.confianca == Decimal("0.91")
    assert sugestao.justificativa == "Conta de luz"
    assert sugestao.motivos == []


@pytest.mark.parametrize(
    ("texto", "motivo"),
    [
        ("não sei", "não é um JSON válido"),
        ("", "não é um JSON válido"),
        ("[]", "não é um JSON válido"),
        ('{"categoria": "3.02"}', "não é um JSON válido"),
        (resposta(extra=1), "não é um JSON válido"),
        (resposta(confianca="alta"), "não é um JSON válido"),
        (resposta(confianca=True), "não é um JSON válido"),
        (resposta(confianca=float("nan")), "não é um JSON válido"),
        (resposta(confianca=1.2), "não é um JSON válido"),
        (resposta(confianca=-0.1), "não é um JSON válido"),
        (resposta(justificativa=None), "não é um JSON válido"),
        (resposta(categoria=3.02), "não é um JSON válido"),
        (resposta(justificativa="a\x00b"), "não é um JSON válido"),
        (resposta(categoria="9.99"), "a categoria 9.99 não existe"),
        (resposta(categoria=None), "nenhuma categoria sugerida"),
        (resposta(confianca=0.79), "confiança 0,79 abaixo do limite 0,80"),
        (resposta(confianca=0.7999), "abaixo do limite"),
    ],
)
def test_resposta_duvidosa_tem_motivo(texto, motivo):
    assert motivo in " ".join(interpretar(texto, CODIGOS, LIMITE).motivos)


def test_confianca_igual_ao_limite_e_aceita():
    assert interpretar(resposta(confianca=0.8), CODIGOS, LIMITE).motivos == []


def test_categoria_inexistente_nao_e_guardada_como_sugestao():
    assert interpretar(resposta(categoria="9.99"), CODIGOS, LIMITE).categoria is None


# Palavras-chave


@pytest.mark.parametrize(
    ("descricao", "categoria"),
    [
        ("Conta de luz de março", "3.02"),
        ("FATURA DE ÁGUA", "3.03"),
        ("Honorários do advogado", "3.10"),
        ("Passagens para São Paulo", "3.13"),
    ],
)
def test_palavra_clara_define_a_categoria(descricao, categoria):
    texto = PalavrasChave().categorizar(pedido(descricao)).texto
    sugestao = interpretar(texto, CODIGOS, LIMITE)

    assert (sugestao.categoria, sugestao.motivos) == (categoria, [])


@pytest.mark.parametrize(
    ("descricao", "fornecedor"),
    [
        ("Diversos", "Zumbrelix"),  # nada para usar
        ("Conforme combinado", "Luzânfera Energia"),  # só o nome do fornecedor
        ("Curso sobre seguros", "Zumbrelix"),  # duas categorias
    ],
)
def test_palavra_chave_em_duvida_vai_para_revisao(descricao, fornecedor):
    texto = PalavrasChave().categorizar(pedido(descricao, fornecedor)).texto

    assert interpretar(texto, CODIGOS, LIMITE).motivos


def test_palavra_chave_nao_casa_com_o_meio_de_outra_palavra():
    texto = PalavrasChave().categorizar(pedido("Reluzente")).texto

    assert interpretar(texto, CODIGOS, LIMITE).categoria is None


# Modelo de linguagem: a biblioteca verdadeira, com uma rede de mentira


def modelo(responder):
    cliente = anthropic.Anthropic(
        api_key="chave-de-teste",
        max_retries=0,
        http_client=httpx2.Client(transport=httpx2.MockTransport(responder)),
    )
    return ModeloDeLinguagem("claude-haiku-5-5", cliente=cliente)


def corpo(conteudo, stop_reason="end_turn"):
    return {
        "id": "msg_teste",
        "type": "message",
        "role": "assistant",
        "model": "claude-haiku-5-5",
        "content": conteudo,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 700, "output_tokens": 60},
    }


def test_modelo_envia_o_pedido_e_le_a_resposta():
    enviados = []

    def responder(requisicao):
        enviados.append(json.loads(requisicao.content))
        pensamento = {"type": "thinking", "thinking": "", "signature": "x"}
        texto = {"type": "text", "text": resposta()}
        return httpx2.Response(200, json=corpo([pensamento, texto]))

    recebida = modelo(responder).categorizar(pedido("Conta de luz"))

    assert recebida.texto == resposta()
    assert (recebida.tokens_entrada, recebida.tokens_saida) == (700, 60)
    [enviado] = enviados
    assert enviado["model"] == "claude-haiku-5-5"
    formato = enviado["output_config"]["format"]["schema"]
    assert set(formato["properties"]["categoria"]["enum"]) == CODIGOS
    dados = json.loads(enviado["messages"][0]["content"])
    assert dados == {"fornecedor": "Zumbrelix", "descricao": "Conta de luz", "valor": "350.10"}


@pytest.mark.parametrize("motivo", ["refusal", "max_tokens", "schema_enforcement_failed"])
def test_resposta_incompleta_nao_e_usada(motivo):
    conteudo = [{"type": "text", "text": resposta()}]
    recebida = modelo(lambda _: httpx2.Response(200, json=corpo(conteudo, motivo))).categorizar(
        pedido("Conta de luz")
    )

    assert recebida.texto == ""
    assert recebida.problema
    assert recebida.tokens_entrada == 700  # foi cobrada, então o uso é registrado


@pytest.mark.parametrize("codigo", [401, 429, 500])
def test_erro_da_api_vira_falha_sem_mostrar_a_chave(codigo):
    erro = {"type": "error", "error": {"type": "x", "message": "chave-de-teste recusada"}}

    with pytest.raises(FalhaDoModelo) as falha:
        modelo(lambda _: httpx2.Response(codigo, json=erro)).categorizar(pedido("Luz"))

    assert str(codigo) in str(falha.value)
    assert "chave-de-teste" not in str(falha.value)


def test_sem_internet_vira_falha():
    def responder(requisicao):
        raise httpx2.ConnectError("sem rede")

    with pytest.raises(FalhaDoModelo, match="conexão"):
        modelo(responder).categorizar(pedido("Luz"))


# Escolha da versão pelo .env


def test_versao_e_escolhida_pela_configuracao(settings):
    assert isinstance(criar_categorizador(), Simulado)
    settings.CATEGORIZADOR = "palavras_chave"
    assert isinstance(criar_categorizador(), PalavrasChave)
    settings.CATEGORIZADOR = "modelo"
    settings.ANTHROPIC_API_KEY = "chave-de-teste"
    settings.CATEGORIZACAO_MODELO = "claude-haiku-5-5"
    assert criar_categorizador().modelo == "claude-haiku-5-5"


@pytest.mark.parametrize("nome", ["modelo", "outro"])
def test_configuracao_incompleta_e_avisada(settings, nome):
    settings.CATEGORIZADOR = nome

    with pytest.raises(ConfiguracaoInvalida):
        criar_categorizador()
