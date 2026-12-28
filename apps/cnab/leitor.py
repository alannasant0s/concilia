"""Lê o retorno CNAB 240 de pagamento de boletos.

O que afeta dinheiro é conferido com rigor, e um erro recusa o arquivo inteiro. Campos que o
sistema não usa podem vir em branco. Este módulo não acessa o banco de dados.
"""

from dataclasses import dataclass, field, replace
from datetime import date, datetime
from decimal import Decimal

from apps.cnab.layout import TAMANHO, ler_linha

TIPOS_ACEITOS = {"PROCESSAMEN", "PROCESSAMEJ"}
MAXIMO_DE_ERROS_NA_MENSAGEM = 10


class RetornoInvalido(Exception):
    def __init__(self, erros: list[str]):
        self.erros = erros
        mostrados = erros[:MAXIMO_DE_ERROS_NA_MENSAGEM]
        if len(erros) > len(mostrados):
            mostrados.append(f"e mais {len(erros) - len(mostrados)} erros")
        super().__init__("; ".join(mostrados))


@dataclass(frozen=True)
class PagamentoLido:
    linha: int
    seu_numero: str
    codigo_barras: str
    valor_titulo: Decimal
    desconto: Decimal
    acrescimo: Decimal
    valor_pago: Decimal
    vencimento: date | None
    data_pagamento: date | None
    ocorrencias: tuple[str, ...]
    beneficiario_nome: str = ""
    beneficiario_cnpj: str = ""
    autenticacao: str = ""


@dataclass
class Retorno:
    banco: str
    sequencia: str
    data_geracao: date | None
    pagamentos: list[PagamentoLido] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


class _Leitor:
    def __init__(self, linhas: list[str]):
        self.linhas = linhas
        self.erros: list[str] = []

    def erro(self, numero: int, motivo: str) -> None:
        self.erros.append(f"linha {numero}: {motivo}")

    def recusar_se_houver_erros(self) -> None:
        if self.erros:
            raise RetornoInvalido(self.erros)

    # Conversões: registram o erro e seguem, para mostrar todos os problemas de uma vez.

    def _inteiro(self, numero: int, nome: str, texto: str) -> int:
        if not (texto.isascii() and texto.isdigit()):
            self.erro(numero, f"{nome} deve ter só dígitos, mas veio '{texto}'")
            return 0
        return int(texto)

    def _dinheiro(self, numero: int, nome: str, texto: str) -> Decimal:
        return Decimal(self._inteiro(numero, nome, texto)).scaleb(-2)

    def _data(self, numero: int, nome: str, texto: str) -> date | None:
        if not texto.strip("0"):  # zeros ou brancos: o banco não informou
            return None
        try:
            if len(texto) != 8 or not texto.isascii() or not texto.isdigit():
                raise ValueError
            return datetime.strptime(texto, "%d%m%Y").date()
        except ValueError:
            self.erro(numero, f"{nome} inválida: '{texto}'")
            return None

    def ler(self) -> Retorno:
        for numero, linha in enumerate(self.linhas, start=1):
            if len(linha) != TAMANHO:
                self.erro(numero, f"tem {len(linha)} posições, o esperado são {TAMANHO}")
        # Com o tamanho errado, as posições não valem e os outros erros seriam enganosos.
        self.recusar_se_houver_erros()

        retorno = self._ler_cabecalho()
        for numero, linha in enumerate(self.linhas, start=1):
            if linha[:3] != retorno.banco:
                self.erro(numero, f"banco {linha[:3]} diferente do cabeçalho ({retorno.banco})")
        if self.linhas[-1][7] != "9" or len(self.linhas) < 2:
            self.erro(len(self.linhas), "o arquivo não termina com o registro 9")
            self.recusar_se_houver_erros()

        lotes = self._ler_lotes(retorno)
        if not retorno.pagamentos:
            self.erros.append("o arquivo não tem pagamentos")
        self.recusar_se_houver_erros()
        self._conferir_final_do_arquivo(retorno, lotes)
        return retorno

    def _ler_cabecalho(self) -> Retorno:
        if self.linhas[0][7] != "0":
            self.erro(1, "o arquivo não começa com o registro 0")
            self.recusar_se_houver_erros()
        campos = ler_linha("cabecalho_arquivo", self.linhas[0])
        tipo = campos["tipo_retorno"]
        if campos["remessa_retorno"] != "2":
            self.erro(1, "o arquivo é uma remessa, não um retorno")
        elif tipo.startswith("PREVIA"):
            self.erro(1, "é um retorno de prévia, que só informa agendamento, não pagamento")
        elif tipo not in TIPOS_ACEITOS:
            self.erro(1, f"tipo de retorno não aceito: '{tipo}'")
        self.recusar_se_houver_erros()
        return Retorno(
            banco=campos["banco"],
            sequencia=campos["sequencia_arquivo"],
            data_geracao=self._data(1, "data de geração", campos["data_geracao"]),
        )

    def _ler_lotes(self, retorno: Retorno) -> int:
        """Percorre os lotes em ordem e devolve a quantidade."""
        lotes = 0
        inicio = 0  # linha do cabeçalho do lote aberto; 0 quando não há lote aberto
        sequencia = 0
        pagamentos: list[PagamentoLido] = []
        for numero, linha in enumerate(self.linhas[1:-1], start=2):
            tipo = linha[7]
            if tipo == "1":
                if inicio:
                    self.erro(numero, "novo lote antes do final do anterior")
                lotes += 1
                inicio, sequencia, pagamentos = numero, 0, []
            elif not inicio:
                self.erro(numero, f"registro {tipo} fora de um lote")
                continue
            if linha[3:7] != f"{lotes:04d}":
                self.erro(numero, f"lote {linha[3:7]}, o esperado era {lotes:04d}")
            if tipo == "3":
                sequencia += 1
                if linha[8:13] != f"{sequencia:05d}":
                    self.erro(numero, f"sequência {linha[8:13]}, o esperado era {sequencia:05d}")
                self._ler_detalhe(numero, linha, pagamentos)
            elif tipo == "5":
                self._conferir_final_do_lote(numero, linha, numero - inicio + 1, pagamentos)
                retorno.pagamentos += pagamentos
                inicio = 0
            elif tipo != "1":
                self.erro(numero, f"registro {tipo} não esperado")
        if inicio:
            self.erro(len(self.linhas), "o último lote não tem o registro 5")
        return lotes

    def _ler_detalhe(self, numero: int, linha: str, pagamentos: list[PagamentoLido]) -> None:
        segmento = linha[13]
        if segmento == "J" and self._e_j52(linha):
            campos = ler_linha("segmento_j52", linha)
            if not pagamentos or pagamentos[-1].beneficiario_cnpj:
                self.erro(numero, "segmento J-52 sem um segmento J antes")
                return
            cnpj = campos["beneficiario_inscricao"]
            pagamentos[-1] = replace(
                pagamentos[-1],
                beneficiario_nome=campos["beneficiario_nome"],
                beneficiario_cnpj=cnpj[-14:] or "?",
            )
        elif segmento == "J":
            self._exigir_j52(numero, pagamentos)
            pagamentos.append(self._ler_pagamento(numero, linha))
        elif segmento == "Z":
            if not pagamentos:
                self.erro(numero, "segmento Z sem um pagamento antes")
                return
            campos = ler_linha("segmento_z", linha)
            pagamentos[-1] = replace(
                pagamentos[-1],
                autenticacao=campos["autenticacao_bancaria"] or campos["autenticacao_legislacao"],
            )
        else:
            self.erro(numero, f"segmento {segmento} não é de pagamento de boleto")

    @staticmethod
    def _e_j52(linha: str) -> bool:
        # As posições 18 e 19 também iniciam o código de barras, que pode começar com 52.
        # O J tem 44 dígitos ali; no J-52, o trecho inclui o nome do pagador.
        return linha[17:19] == "52" and not linha[17:61].isdigit()

    def _exigir_j52(self, numero: int, pagamentos: list[PagamentoLido]) -> None:
        if pagamentos and not pagamentos[-1].beneficiario_cnpj:
            self.erro(numero, f"o pagamento da linha {pagamentos[-1].linha} não tem segmento J-52")

    def _ler_pagamento(self, numero: int, linha: str) -> PagamentoLido:
        campos = ler_linha("segmento_j", linha)
        codigo = campos["codigo_barras"]
        if len(codigo) != 44 or not (codigo.isascii() and codigo.isdigit()):
            self.erro(numero, f"código de barras deve ter 44 dígitos, mas veio '{codigo}'")
        texto = linha[230:240]
        pares = (texto[i : i + 2].strip() for i in range(0, 10, 2))
        ocorrencias = tuple(dict.fromkeys(par for par in pares if par))
        if not ocorrencias:
            self.erro(numero, "ocorrência em branco, não dá para saber se foi pago")
        return PagamentoLido(
            linha=numero,
            seu_numero=campos["seu_numero"],
            codigo_barras=codigo,
            valor_titulo=self._dinheiro(numero, "valor do título", campos["valor_titulo"]),
            desconto=self._dinheiro(numero, "desconto", campos["desconto"]),
            acrescimo=self._dinheiro(numero, "acréscimo", campos["acrescimo"]),
            valor_pago=self._dinheiro(numero, "valor pago", campos["valor_pago"]),
            vencimento=self._data(numero, "data de vencimento", campos["vencimento"]),
            data_pagamento=self._data(numero, "data do pagamento", campos["data_pagamento"]),
            ocorrencias=ocorrencias,
        )

    def _conferir_final_do_lote(
        self, numero: int, linha: str, registros: int, pagamentos: list[PagamentoLido]
    ) -> None:
        self._exigir_j52(numero, pagamentos)
        campos = ler_linha("final_lote", linha)
        informado = self._inteiro(numero, "quantidade de registros", campos["quantidade_registros"])
        if informado != registros:
            self.erro(numero, f"o lote informa {informado} registros, mas tem {registros}")
        total = self._dinheiro(numero, "valor total", campos["valor_total"])
        soma = sum((p.valor_pago for p in pagamentos), Decimal("0.00"))
        if total != soma:
            self.erro(numero, f"o lote informa total de {total}, mas a soma é {soma}")

    def _conferir_final_do_arquivo(self, retorno: Retorno, lotes: int) -> None:
        """Só avisa: há bancos que não contam o segmento Z aqui, e o lote já foi conferido."""
        campos = ler_linha("final_arquivo", self.linhas[-1])
        for nome, informado, real in (
            ("lotes", campos["quantidade_lotes"], lotes),
            ("registros", campos["quantidade_registros"], len(self.linhas)),
        ):
            if not informado.isdigit() or int(informado) != real:
                retorno.avisos.append(
                    f"o final do arquivo informa {informado or 'nada'} em {nome}, mas há {real}"
                )


def ler_retorno(conteudo: bytes) -> Retorno:
    # O manual do BB define a codificação ISO-8859-1. A linha pode terminar em CRLF ou LF.
    texto = conteudo.decode("latin-1").replace("\r\n", "\n").rstrip("\n")
    if not texto:
        raise RetornoInvalido(["o arquivo está vazio"])
    return _Leitor(texto.split("\n")).ler()
