"""Código de barras (44 posições) e linha digitável (47 dígitos) do boleto.

As regras estão na seção 7 do PROJETO.md. Este módulo não depende do Django.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

REINICIO_DO_FATOR = date(2025, 2, 22)
MOEDA_REAL = "9"


class CodigoInvalido(ValueError):
    """O código, a linha ou um dos valores não segue as regras do boleto."""


@dataclass(frozen=True)
class DadosDoCodigo:
    banco: str
    vencimento: date
    valor: Decimal
    campo_livre: str


def _exigir_digitos(texto: str, tamanho: int, nome: str) -> None:
    if len(texto) != tamanho or not (texto.isascii() and texto.isdigit()):
        raise CodigoInvalido(f"{nome} deve ter {tamanho} dígitos")


def modulo10(numero: str) -> int:
    """Dígito dos três primeiros campos da linha: pesos 2 e 1, da direita para a esquerda."""
    soma = 0
    for indice, digito in enumerate(reversed(numero)):
        produto = int(digito) * (2 if indice % 2 == 0 else 1)
        soma += produto // 10 + produto % 10
    return (10 - soma % 10) % 10


def dv_codigo_barras(sem_digito: str) -> int:
    """Dígito geral do código de barras: pesos de 2 a 9, da direita para a esquerda."""
    _exigir_digitos(sem_digito, 43, "Código sem dígito")
    soma = sum(int(d) * (2 + i % 8) for i, d in enumerate(reversed(sem_digito)))
    digito = 11 - soma % 11
    return 1 if digito in (10, 11) else digito


def fator_vencimento(vencimento: date) -> int:
    fator = 1000 + (vencimento - REINICIO_DO_FATOR).days
    if not 1000 <= fator <= 9999:
        raise CodigoInvalido(f"Vencimento fora do período do fator: {vencimento}")
    return fator


def vencimento_do_fator(fator: int) -> date:
    if not 1000 <= fator <= 9999:
        raise CodigoInvalido(f"Fator de vencimento inválido: {fator}")
    return REINICIO_DO_FATOR + timedelta(days=fator - 1000)


def _valor_em_centavos(valor: Decimal) -> str:
    if not isinstance(valor, Decimal):
        raise TypeError("O valor deve ser Decimal")
    centavos = valor * 100
    if centavos != centavos.to_integral_value() or not 0 <= centavos < 10**10:
        raise CodigoInvalido(f"Valor inválido para o boleto: {valor}")
    return f"{int(centavos):010d}"


def montar_codigo_barras(banco: str, vencimento: date, valor: Decimal, campo_livre: str) -> str:
    _exigir_digitos(banco, 3, "Banco")
    _exigir_digitos(campo_livre, 25, "Campo livre")
    inicio = banco + MOEDA_REAL
    fim = f"{fator_vencimento(vencimento)}{_valor_em_centavos(valor)}{campo_livre}"
    return f"{inicio}{dv_codigo_barras(inicio + fim)}{fim}"


def validar_codigo_barras(codigo: str) -> None:
    _exigir_digitos(codigo, 44, "Código de barras")
    if codigo[3] != MOEDA_REAL:
        raise CodigoInvalido("Moeda diferente de real")
    if int(codigo[4]) != dv_codigo_barras(codigo[:4] + codigo[5:]):
        raise CodigoInvalido("Dígito geral do código de barras não confere")


def ler_codigo_barras(codigo: str) -> DadosDoCodigo:
    validar_codigo_barras(codigo)
    return DadosDoCodigo(
        banco=codigo[:3],
        vencimento=vencimento_do_fator(int(codigo[5:9])),
        valor=Decimal(codigo[9:19]).scaleb(-2),
        campo_livre=codigo[19:],
    )


def codigo_para_linha(codigo: str) -> str:
    validar_codigo_barras(codigo)
    livre = codigo[19:]
    campos = (codigo[:4] + livre[:5], livre[5:15], livre[15:])
    return "".join(f"{c}{modulo10(c)}" for c in campos) + codigo[4] + codigo[5:19]


def linha_para_codigo(linha: str) -> str:
    """Aceita a linha com ou sem pontos e espaços e confere todos os dígitos."""
    linha = linha.replace(".", "").replace(" ", "")
    _exigir_digitos(linha, 47, "Linha digitável")
    campos = (linha[:10], linha[10:21], linha[21:32])
    for numero, campo in enumerate(campos, start=1):
        if int(campo[-1]) != modulo10(campo[:-1]):
            raise CodigoInvalido(f"Dígito do campo {numero} da linha digitável não confere")
    um, dois, tres = (campo[:-1] for campo in campos)
    codigo = um[:4] + linha[32:] + um[4:] + dois + tres
    validar_codigo_barras(codigo)
    return codigo


def formatar_linha(linha: str) -> str:
    _exigir_digitos(linha, 47, "Linha digitável")
    return (
        f"{linha[:5]}.{linha[5:10]} {linha[10:15]}.{linha[15:21]} "
        f"{linha[21:26]}.{linha[26:32]} {linha[32]} {linha[33:]}"
    )
