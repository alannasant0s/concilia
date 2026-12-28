"""Posições dos registros do CNAB 240 para pagamento de boletos.

Fonte: manual "Particularidades BB - CNAB240", novembro/2019, páginas 4, 7, 13, 14, 27, 28 e 29,
conferido com o padrão FEBRABAN 10.11. As posições começam em 1 e incluem o fim, como no manual.
Este módulo não depende do Django.
"""

from dataclasses import dataclass

TAMANHO = 240


class LayoutInvalido(ValueError):
    """O valor não cabe no campo ou não respeita o formato dele."""


@dataclass(frozen=True)
class Campo:
    nome: str
    inicio: int
    fim: int
    tipo: str  # "num": zeros à esquerda; "alfa": espaços à direita
    padrao: str = ""

    @property
    def tamanho(self) -> int:
        return self.fim - self.inicio + 1

    def formatar(self, valor: str) -> str:
        if len(valor) > self.tamanho:
            raise LayoutInvalido(f"{self.nome}: '{valor}' passa de {self.tamanho} posições")
        if not valor.isascii() or not (valor.isprintable()):
            raise LayoutInvalido(f"{self.nome}: '{valor}' tem caractere não permitido")
        if self.tipo == "num":
            if valor and not valor.isdigit():
                raise LayoutInvalido(f"{self.nome}: '{valor}' deve ter só dígitos")
            return valor.zfill(self.tamanho)
        return valor.ljust(self.tamanho)


def _controle(registro: str, lote: str = "") -> tuple[Campo, ...]:
    return (
        Campo("banco", 1, 3, "num"),
        Campo("lote", 4, 7, "num", lote),
        Campo("tipo_registro", 8, 8, "num", registro),
    )


def _empresa() -> tuple[Campo, ...]:
    """Posições 18 a 102, iguais no cabeçalho do arquivo e no do lote."""
    return (
        Campo("tipo_inscricao", 18, 18, "num", "2"),
        Campo("inscricao", 19, 32, "num"),
        Campo("convenio", 33, 41, "num"),
        Campo("convenio_codigo", 42, 45, "num", "0126"),
        Campo("convenio_reservado", 46, 50, "alfa"),
        Campo("arquivo_teste", 51, 52, "alfa"),
        Campo("agencia", 53, 57, "num"),
        Campo("agencia_dv", 58, 58, "alfa"),
        Campo("conta", 59, 70, "num"),
        Campo("conta_dv", 71, 71, "alfa"),
        Campo("agencia_conta_dv", 72, 72, "alfa", "0"),
        Campo("nome_empresa", 73, 102, "alfa"),
    )


REGISTROS: dict[str, tuple[Campo, ...]] = {
    "cabecalho_arquivo": (
        *_controle("0", "0000"),
        Campo("cnab_1", 9, 17, "alfa"),
        *_empresa(),
        Campo("nome_banco", 103, 132, "alfa"),
        Campo("cnab_2", 133, 142, "alfa"),
        Campo("remessa_retorno", 143, 143, "num"),
        Campo("data_geracao", 144, 151, "num"),
        Campo("hora_geracao", 152, 157, "num"),
        Campo("sequencia_arquivo", 158, 163, "num"),
        Campo("versao_layout", 164, 166, "num", "103"),
        Campo("densidade", 167, 171, "num"),
        # O manual divide o campo reservado 172 a 191: o tipo do retorno fica em 181 a 191.
        Campo("reservado_banco", 172, 180, "alfa"),
        Campo("tipo_retorno", 181, 191, "alfa"),
        Campo("reservado_empresa", 192, 211, "alfa"),
        Campo("cnab_3", 212, 222, "alfa"),
        Campo("cobranca_sem_papel", 223, 225, "alfa"),
        Campo("controle_vans", 226, 228, "num"),
        Campo("tipo_servico", 229, 230, "num"),
        Campo("ocorrencias", 231, 240, "alfa", "0000000000"),
    ),
    "cabecalho_lote": (
        *_controle("1"),
        Campo("operacao", 9, 9, "alfa", "C"),
        Campo("servico", 10, 11, "num", "98"),
        Campo("forma_lancamento", 12, 13, "num"),
        Campo("versao_layout", 14, 16, "num", "040"),
        Campo("cnab_1", 17, 17, "alfa"),
        *_empresa(),
        Campo("mensagem", 103, 142, "alfa"),
        Campo("logradouro", 143, 172, "alfa"),
        Campo("numero", 173, 177, "num"),
        Campo("complemento", 178, 192, "alfa"),
        Campo("cidade", 193, 212, "alfa"),
        Campo("cep", 213, 217, "num"),
        Campo("complemento_cep", 218, 220, "alfa"),
        Campo("estado", 221, 222, "alfa"),
        Campo("cnab_2", 223, 230, "alfa"),
        Campo("ocorrencias", 231, 240, "alfa"),
    ),
    "segmento_j": (
        *_controle("3"),
        Campo("sequencia", 9, 13, "num"),
        Campo("segmento", 14, 14, "alfa", "J"),
        Campo("tipo_movimento", 15, 15, "num"),
        Campo("codigo_movimento", 16, 17, "num"),
        Campo("codigo_barras", 18, 61, "num"),
        Campo("nome_beneficiario", 62, 91, "alfa"),
        Campo("vencimento", 92, 99, "num"),
        Campo("valor_titulo", 100, 114, "num"),
        Campo("desconto", 115, 129, "num"),
        Campo("acrescimo", 130, 144, "num"),
        Campo("data_pagamento", 145, 152, "num"),
        Campo("valor_pago", 153, 167, "num"),
        Campo("quantidade_moeda", 168, 182, "num"),
        Campo("seu_numero", 183, 202, "alfa"),
        Campo("nosso_numero", 203, 222, "alfa"),
        Campo("codigo_moeda", 223, 224, "num", "09"),
        Campo("cnab_1", 225, 230, "alfa"),
        Campo("ocorrencias", 231, 240, "alfa"),
    ),
    "segmento_j52": (
        *_controle("3"),
        Campo("sequencia", 9, 13, "num"),
        Campo("segmento", 14, 14, "alfa", "J"),
        Campo("cnab_1", 15, 15, "alfa"),
        Campo("codigo_movimento", 16, 17, "num"),
        Campo("registro_opcional", 18, 19, "num", "52"),
        Campo("pagador_tipo", 20, 20, "num", "2"),
        Campo("pagador_inscricao", 21, 35, "num"),
        Campo("pagador_nome", 36, 75, "alfa"),
        Campo("beneficiario_tipo", 76, 76, "num", "2"),
        Campo("beneficiario_inscricao", 77, 91, "num"),
        Campo("beneficiario_nome", 92, 131, "alfa"),
        Campo("sacador_tipo", 132, 132, "num"),
        Campo("sacador_inscricao", 133, 147, "num"),
        Campo("sacador_nome", 148, 187, "alfa"),
        Campo("cnab_2", 188, 240, "alfa"),
    ),
    # Opcional: só vem quando o convênio tem retorno com autenticação.
    "segmento_z": (
        *_controle("3"),
        Campo("sequencia", 9, 13, "num"),
        Campo("segmento", 14, 14, "alfa", "Z"),
        Campo("autenticacao_legislacao", 15, 78, "alfa"),
        Campo("autenticacao_bancaria", 79, 103, "alfa"),
        Campo("cnab_1", 104, 230, "alfa"),
        Campo("ocorrencias", 231, 240, "alfa"),
    ),
    "final_lote": (
        *_controle("5"),
        Campo("cnab_1", 9, 17, "alfa"),
        Campo("quantidade_registros", 18, 23, "num"),
        Campo("valor_total", 24, 41, "num"),
        Campo("quantidade_moeda", 42, 59, "num"),
        Campo("aviso_debito", 60, 65, "num"),
        Campo("cnab_2", 66, 230, "alfa"),
        Campo("ocorrencias", 231, 240, "alfa"),
    ),
    "final_arquivo": (
        *_controle("9", "9999"),
        Campo("cnab_1", 9, 17, "alfa"),
        Campo("quantidade_lotes", 18, 23, "num"),
        Campo("quantidade_registros", 24, 29, "num"),
        Campo("contas_conciliacao", 30, 35, "num"),
        Campo("cnab_2", 36, 240, "alfa"),
    ),
}


def montar_linha(registro: str, valores: dict[str, str]) -> str:
    """Monta uma linha de 240 posições. Campo omitido usa o valor padrão, zeros ou espaços."""
    campos = REGISTROS[registro]
    desconhecidos = valores.keys() - {campo.nome for campo in campos}
    if desconhecidos:
        raise LayoutInvalido(f"{registro}: campos desconhecidos {sorted(desconhecidos)}")
    return "".join(campo.formatar(valores.get(campo.nome, campo.padrao)) for campo in campos)


def ler_linha(registro: str, linha: str) -> dict[str, str]:
    """Separa a linha em campos, sem converter nem validar o conteúdo."""
    return {
        campo.nome: linha[campo.inicio - 1 : campo.fim].strip() for campo in REGISTROS[registro]
    }
