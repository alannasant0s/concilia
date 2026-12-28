"""Os valores esperados foram calculados à mão, sem usar o código testado."""

from datetime import date
from decimal import Decimal

import pytest

from apps.boletos.codigos import (
    CodigoInvalido,
    codigo_para_linha,
    dv_codigo_barras,
    fator_vencimento,
    formatar_linha,
    ler_codigo_barras,
    linha_para_codigo,
    modulo10,
    montar_codigo_barras,
    vencimento_do_fator,
)

# Banco 999, vencimento 01/01/2026 (fator 1313), R$ 100,00 e campo livre zerado.
# Módulo 11: 9*(4+3+2+9) + 1*8 + 3*7 + 1*6 + 3*5 + 1*7 = 219; resto 10; dígito 11 - 10 = 1.
# Módulo 10 do campo 1 (999900000): 9 + 9 + 9 + 9 = 36; dígito 40 - 36 = 4.
CODIGO = "9999" + "1" + "1313" + "0000010000" + "0" * 25
LINHA = "9999000004" + "00000000000" + "00000000000" + "1" + "13130000010000"


@pytest.mark.parametrize(
    ("vencimento", "fator"),
    [(date(2025, 2, 22), 1000), (date(2026, 1, 1), 1313), (date(2026, 12, 31), 1677)],
)
def test_fator_de_vencimento(vencimento, fator):
    assert fator_vencimento(vencimento) == fator
    assert vencimento_do_fator(fator) == vencimento


def test_fator_recusa_data_anterior_ao_reinicio():
    with pytest.raises(CodigoInvalido):
        fator_vencimento(date(2025, 2, 21))


@pytest.mark.parametrize(
    ("numero", "digito"),
    [("01230067896", 3), ("999900000", 4), ("0000000000", 0), ("5", 9)],
)
def test_modulo10(numero, digito):
    assert modulo10(numero) == digito


@pytest.mark.parametrize(
    ("final", "digito"),
    [
        ("1", 9),  # soma 2, 11 - 2
        ("0", 1),  # resto 0 daria 11, que vira 1
        ("6", 1),  # soma 12, resto 1 daria 10, que vira 1
        ("10000000", 2),  # oitavo dígito, peso 9
        ("100000000", 9),  # nono dígito, o peso volta para 2
    ],
)
def test_modulo11_do_codigo_de_barras(final, digito):
    assert dv_codigo_barras(final.zfill(43)) == digito


def test_monta_codigo_e_linha_calculados_a_mao():
    codigo = montar_codigo_barras("999", date(2026, 1, 1), Decimal("100.00"), "0" * 25)

    assert codigo == CODIGO
    assert codigo_para_linha(codigo) == LINHA
    assert formatar_linha(LINHA) == "99990.00004 00000.000000 00000.000000 1 13130000010000"


def test_ida_e_volta_sem_perda():
    codigo = montar_codigo_barras(
        "999", date(2026, 7, 15), Decimal("1234.56"), "1234567890123456789012345"
    )
    linha = codigo_para_linha(codigo)

    assert len(codigo) == 44
    assert len(linha) == 47
    assert linha_para_codigo(linha) == codigo
    assert linha_para_codigo(formatar_linha(linha)) == codigo

    dados = ler_codigo_barras(codigo)
    assert dados.banco == "999"
    assert dados.vencimento == date(2026, 7, 15)
    assert dados.valor == Decimal("1234.56")
    assert isinstance(dados.valor, Decimal)


def test_trocar_qualquer_digito_da_linha_e_detectado():
    codigo = montar_codigo_barras(
        "999", date(2026, 7, 15), Decimal("1234.56"), "1234567890123456789012345"
    )
    linha = codigo_para_linha(codigo)
    for posicao in range(32):  # três primeiros campos, protegidos pelo módulo 10
        trocado = str((int(linha[posicao]) + 1) % 10)
        with pytest.raises(CodigoInvalido):
            linha_para_codigo(linha[:posicao] + trocado + linha[posicao + 1 :])


@pytest.mark.parametrize("linha", ["", "123", "9" * 48, "A" * 47])
def test_linha_com_formato_errado_e_recusada(linha):
    with pytest.raises(CodigoInvalido):
        linha_para_codigo(linha)


@pytest.mark.parametrize("valor", [100.0, Decimal("1.001"), Decimal("-1"), Decimal("1e9")])
def test_valor_invalido_e_recusado(valor):
    with pytest.raises((CodigoInvalido, TypeError)):
        montar_codigo_barras("999", date(2026, 1, 1), valor, "0" * 25)
