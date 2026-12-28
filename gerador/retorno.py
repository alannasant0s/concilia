"""Escreve os retornos de processamento CNAB 240, um arquivo por mês de pagamento."""

import unicodedata
from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal
from itertools import count, groupby
from pathlib import Path
from random import Random

from apps.cnab.layout import montar_linha
from gerador.dados import BANCO, Dados, Pagamento

CONFIRMADO = "00"
# Manual do BB, páginas 30 a 34: sem fundos, cancelado, conta sem saldo e título bloqueado.
CODIGOS_REJEICAO = ("01", "02", "HF", "ZE")
BOLETO_DO_PROPRIO_BANCO = "30"


def _texto(valor: str, tamanho: int) -> str:
    """Maiúsculas sem acento, cortadas no tamanho do campo."""
    sem_acento = unicodedata.normalize("NFKD", valor).encode("ascii", "ignore").decode()
    return sem_acento.upper()[:tamanho]


def _data(dia: date) -> str:
    return f"{dia:%d%m%Y}"


def _centavos(valor: Decimal) -> str:
    centavos = valor * 100
    if centavos != centavos.to_integral_value() or centavos < 0:
        raise ValueError(f"Valor inválido para o CNAB: {valor}")
    return str(int(centavos))


def _ocorrencia(dados: Dados, pagamento: Pagamento) -> str:
    if not pagamento.rejeitado:
        return CONFIRMADO
    return Random(f"{dados.semente}-{pagamento.seu_numero}").choice(CODIGOS_REJEICAO)


def _autenticacao(dados: Dados, pagamento: Pagamento) -> str:
    numero = Random(f"autenticacao-{dados.semente}-{pagamento.seu_numero}").getrandbits(32)
    return f"FICTICIO{numero:08X}"


def montar_retorno(
    dados: Dados,
    pagamentos: Sequence[Pagamento],
    sequencia: int,
    com_autenticacao: bool = False,
) -> str:
    pagador = dados.pagador
    empresa = {
        "inscricao": pagador.cnpj,
        "convenio": "999999999",
        "arquivo_teste": "TS",
        "agencia": "9999",
        "agencia_dv": "0",
        "conta": "99999",
        "conta_dv": "0",
        "nome_empresa": _texto(pagador.nome, 30),
    }
    gerado_em = max(p.data_pagamento for p in pagamentos) + timedelta(days=1)
    lote = {"banco": BANCO, "lote": "1"}

    linhas = [
        montar_linha(
            "cabecalho_arquivo",
            empresa
            | {
                "banco": BANCO,
                "nome_banco": "BANCO FICTICIO",
                "remessa_retorno": "2",
                "data_geracao": _data(gerado_em),
                "sequencia_arquivo": str(sequencia),
                # "PROCESSAMEN" com a última letra trocada por J, como o manual manda.
                "tipo_retorno": "PROCESSAMEJ",
                "reservado_empresa": "DADOS FICTICIOS",
            },
        ),
        montar_linha(
            "cabecalho_lote",
            empresa
            | lote
            | {"forma_lancamento": BOLETO_DO_PROPRIO_BANCO, "ocorrencias": CONFIRMADO},
        ),
    ]
    numero_no_lote = count(1)
    for pagamento in pagamentos:
        linhas.append(
            montar_linha(
                "segmento_j",
                lote
                | {
                    "sequencia": str(next(numero_no_lote)),
                    "codigo_barras": pagamento.codigo_barras,
                    "nome_beneficiario": _texto(pagamento.beneficiario.nome, 30),
                    "vencimento": _data(pagamento.vencimento),
                    "valor_titulo": _centavos(pagamento.valor_titulo),
                    "desconto": _centavos(pagamento.desconto),
                    "acrescimo": _centavos(pagamento.acrescimo),
                    "data_pagamento": _data(pagamento.data_pagamento),
                    "valor_pago": _centavos(pagamento.valor_pago),
                    "seu_numero": pagamento.seu_numero,
                    "nosso_numero": pagamento.codigo_barras[19:34],
                    "ocorrencias": _ocorrencia(dados, pagamento),
                },
            )
        )
        linhas.append(
            montar_linha(
                "segmento_j52",
                lote
                | {
                    "sequencia": str(next(numero_no_lote)),
                    "pagador_inscricao": pagador.cnpj,
                    "pagador_nome": _texto(pagador.nome, 40),
                    "beneficiario_inscricao": pagamento.beneficiario.cnpj,
                    "beneficiario_nome": _texto(pagamento.beneficiario.nome, 40),
                },
            )
        )
        if com_autenticacao and not pagamento.rejeitado:
            linhas.append(
                montar_linha(
                    "segmento_z",
                    lote
                    | {
                        "sequencia": str(next(numero_no_lote)),
                        "autenticacao_bancaria": _autenticacao(dados, pagamento),
                        "ocorrencias": CONFIRMADO,
                    },
                )
            )
    # O manual soma o valor de todos os segmentos J, inclusive os rejeitados.
    total = sum((p.valor_pago for p in pagamentos), Decimal("0.00"))
    linhas.append(
        montar_linha(
            "final_lote",
            lote
            | {
                "quantidade_registros": str(len(linhas)),  # sem o cabeçalho do arquivo, com este
                "valor_total": _centavos(total),
                "ocorrencias": CONFIRMADO,
            },
        )
    )
    linhas.append(
        montar_linha(
            "final_arquivo",
            {
                "banco": BANCO,
                "quantidade_lotes": "1",
                "quantidade_registros": str(len(linhas) + 1),
            },
        )
    )
    return "".join(f"{linha}\r\n" for linha in linhas)


def gravar_retornos(dados: Dados, destino: Path) -> int:
    """Grava os arquivos e devolve a quantidade."""
    destino.mkdir(parents=True, exist_ok=True)
    por_mes = groupby(dados.pagamentos, key=lambda p: f"{p.data_pagamento:%Y_%m}")
    sequencia = 0
    for sequencia, (mes, pagamentos) in enumerate(por_mes, start=1):
        # Um arquivo sim, outro não, para o leitor ser testado nos dois formatos.
        com_autenticacao = sequencia % 2 == 0
        texto = montar_retorno(dados, list(pagamentos), sequencia, com_autenticacao)
        (destino / f"retorno_{mes}.ret").write_bytes(texto.encode("ascii"))
    return sequencia
