"""Importa os CSVs. Um arquivo entra inteiro ou não entra."""

import csv
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from hashlib import sha256

from django.core.exceptions import ValidationError
from django.db import IntegrityError, models, transaction

from apps.financeiro.models import CategoriaContabil, ContaAPagar, Fornecedor, Importacao

MAXIMO_DE_ERROS_NA_MENSAGEM = 20


class ErroImportacao(Exception):
    def __init__(self, nome_arquivo: str, erros: list[str]):
        self.erros = erros
        mostrados = erros[:MAXIMO_DE_ERROS_NA_MENSAGEM]
        if len(erros) > len(mostrados):
            mostrados.append(f"e mais {len(erros) - len(mostrados)} erros")
        super().__init__(f"{nome_arquivo} recusado: " + "; ".join(mostrados))


@dataclass(frozen=True)
class Resultado:
    importacao: Importacao
    ja_importado: bool = False


def _codigo(texto: str) -> int:
    if not re.fullmatch(r"[0-9]{1,9}", texto):
        raise ValueError("deve ser um número inteiro")
    return int(texto)


def _valor(texto: str) -> Decimal:
    if not re.fullmatch(r"[0-9]{1,10}\.[0-9]{2}", texto):
        raise ValueError("deve ser positivo, com ponto e duas casas, como 1234.56")
    valor = Decimal(texto)
    if valor == 0:
        raise ValueError("deve ser maior que zero")
    return valor


def _data(texto: str) -> date:
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", texto):
        raise ValueError("deve estar no formato AAAA-MM-DD")
    try:
        return date.fromisoformat(texto)
    except ValueError:
        raise ValueError(f"{texto} não existe no calendário") from None


@dataclass(frozen=True)
class Formato:
    modelo: type[models.Model]
    # coluna do CSV -> (campo do modelo, conversão)
    colunas: dict[str, tuple[str, Callable]]
    unicos: tuple[str, ...]  # colunas que não podem se repetir; a primeira identifica o registro


FORMATOS = {
    Importacao.Tipo.PLANO_DE_CONTAS: Formato(
        CategoriaContabil, {"codigo": ("codigo", str), "nome": ("nome", str)}, ("codigo",)
    ),
    Importacao.Tipo.FORNECEDORES: Formato(
        Fornecedor,
        {"id": ("codigo", _codigo), "nome": ("nome", str), "cnpj": ("cnpj", str)},
        ("id", "cnpj"),
    ),
    Importacao.Tipo.CONTAS: Formato(
        ContaAPagar,
        {
            "id": ("codigo", _codigo),
            "fornecedor_id": ("fornecedor", _codigo),
            "descricao": ("descricao", str),
            "valor": ("valor", _valor),
            "vencimento": ("vencimento", _data),
            "seu_numero": ("seu_numero", str),
        },
        ("id", "seu_numero"),
    ),
}


class _Leitor:
    def __init__(self, formato: Formato):
        self.formato = formato
        self.erros: list[str] = []
        self.fornecedores = Fornecedor.objects.in_bulk(field_name="codigo")
        existentes = list(formato.modelo.objects.all())
        # Para cada coluna única, o registro do banco que já usa cada valor.
        self.no_banco = {
            coluna: {getattr(r, self._campo(coluna)): r for r in existentes}
            for coluna in formato.unicos
        }
        self.no_arquivo: dict[str, dict] = {coluna: {} for coluna in formato.unicos}

    def _campo(self, coluna: str) -> str:
        return self.formato.colunas[coluna][0]

    def ler(self, texto: str) -> tuple[int, list[models.Model]]:
        """Devolve a quantidade de linhas e os registros que ainda não estão no banco."""
        leitor = csv.reader(texto.splitlines(keepends=True), strict=True)
        colunas = list(self.formato.colunas)
        novos, lidas = [], 0
        try:
            cabecalho = next(leitor, [])
            if cabecalho != colunas:
                self.erros.append(f"linha 1: as colunas devem ser {', '.join(colunas)}")
                return 0, []
            for celulas in leitor:
                lidas += 1
                inicio = f"linha {leitor.line_num}"
                if len(celulas) != len(colunas):
                    self.erros.append(
                        f"{inicio}: tem {len(celulas)} colunas, o esperado são {len(colunas)}"
                    )
                    continue
                registro, erros = self._converter(dict(zip(colunas, celulas, strict=True)))
                if registro is not None and not erros:
                    erros, novo = self._comparar(registro, leitor.line_num)
                    if novo and not erros:
                        novos.append(registro)
                self.erros += [f"{inicio}: {erro}" for erro in erros]
        except csv.Error as erro:
            self.erros.append(f"linha {leitor.line_num}: CSV malformado ({erro})")
        if not lidas and not self.erros:
            self.erros.append("o arquivo não tem linhas de dados")
        return lidas, novos

    def _converter(self, linha: dict[str, str]) -> tuple[models.Model | None, list[str]]:
        valores, erros = {}, []
        for coluna, (campo, converter) in self.formato.colunas.items():
            try:
                valores[campo] = converter(linha[coluna].strip())
            except ValueError as erro:
                erros.append(f"{coluna} {erro}")
        if "fornecedor" in valores:
            codigo = valores["fornecedor"]
            valores["fornecedor"] = self.fornecedores.get(codigo)
            if valores["fornecedor"] is None:
                erros.append(f"fornecedor {codigo} não cadastrado")
        if erros:
            return None, erros
        registro = self.formato.modelo(**valores)
        try:
            registro.clean_fields(exclude=["fornecedor"])
        except ValidationError as erro:
            colunas = {campo: coluna for coluna, (campo, _) in self.formato.colunas.items()}
            for campo, mensagens in erro.message_dict.items():
                erros.append(f"{colunas.get(campo, campo)}: {' '.join(mensagens)}")
        return registro, erros

    def _comparar(self, registro: models.Model, numero: int) -> tuple[list[str], bool]:
        """Procura repetições no arquivo e diferenças em relação ao banco."""
        erros = []
        for coluna in self.formato.unicos:
            valor = getattr(registro, self._campo(coluna))
            primeira = self.no_arquivo[coluna].setdefault(valor, numero)
            if primeira != numero:
                erros.append(f"{coluna} {valor} repetido, já aparece na linha {primeira}")
        if erros:
            return erros, False

        chave, *outros = self.formato.unicos
        existente = self.no_banco[chave].get(getattr(registro, self._campo(chave)))
        if existente:
            for coluna, (campo, _) in self.formato.colunas.items():
                antes, agora = getattr(existente, campo), getattr(registro, campo)
                if antes != agora:
                    erros.append(
                        f"{coluna} mudou de '{antes}' para '{agora}' em registro existente"
                    )
            return erros, False
        for coluna in outros:
            valor = getattr(registro, self._campo(coluna))
            if valor in self.no_banco[coluna]:
                erros.append(f"{coluna} {valor} já pertence a outro registro")
        return erros, True


def importar_arquivo(tipo: str, nome_arquivo: str, conteudo: bytes, usuario=None) -> Resultado:
    resumo = sha256(conteudo).hexdigest()
    anterior = Importacao.objects.filter(tipo=tipo, hash_sha256=resumo).first()
    if anterior:
        return Resultado(anterior, ja_importado=True)
    try:
        texto = conteudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ErroImportacao(nome_arquivo, ["o arquivo não está em UTF-8"]) from None

    try:
        return Resultado(_gravar(tipo, nome_arquivo, texto, resumo, usuario))
    except IntegrityError:
        # Outra importação do mesmo arquivo terminou enquanto esta lia.
        anterior = Importacao.objects.filter(tipo=tipo, hash_sha256=resumo).first()
        if anterior is None:
            raise
        return Resultado(anterior, ja_importado=True)


def _gravar(tipo: str, nome_arquivo: str, texto: str, resumo: str, usuario) -> Importacao:
    formato = FORMATOS[tipo]
    with transaction.atomic():
        leitor = _Leitor(formato)
        lidas, novos = leitor.ler(texto)
        if leitor.erros:
            raise ErroImportacao(nome_arquivo, leitor.erros)
        formato.modelo.objects.bulk_create(novos)
        return Importacao.objects.create(
            tipo=tipo,
            nome_arquivo=nome_arquivo,
            hash_sha256=resumo,
            usuario=usuario,
            linhas_lidas=lidas,
            linhas_novas=len(novos),
        )
