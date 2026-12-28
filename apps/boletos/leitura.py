"""Lê um boleto em PDF e confere se as informações combinam entre si.

Nenhum dígito é adivinhado: o que não puder ser lido ou conferido vira um problema, com motivo.
Este módulo não acessa o banco de dados.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO

import pdfplumber
import pypdfium2
from pdfplumber.utils.exceptions import PdfminerException
from PIL import Image

from apps.boletos.codigos import CodigoInvalido, ler_codigo_barras, linha_para_codigo
from apps.boletos.imagem import reconhecer_texto, tratamentos

RESOLUCAO = 300  # pontos por polegada, usual para OCR
MAIOR_LADO = 5000  # limite em pixels, para uma página enorme não esgotar a memória

INICIO_DA_LINHA = re.compile(r"\d{5}[.,] ?\d{5}[\d ]")
DATA = re.compile(r"(?<!\d)\d{2}/\d{2}/\d{4}(?!\d)")
CNPJ = re.compile(r"(\d{2})\.(\d{3})\.(\d{3})/(\d{4}) ?- ?(\d{2})(?!\d)")
# Linha com número do documento, nosso número e valor. O OCR pode separar o nosso número.
DOCUMENTO_E_VALOR = re.compile(
    r"^([A-Z0-9]{1,20}) +\d[\d ]*? +((?:\d{1,3}\.)*\d{1,3},\d{2})$", re.MULTILINE
)


@dataclass(frozen=True)
class Campos:
    linha_digitavel: str = ""
    valor: Decimal | None = None
    vencimento: date | None = None
    seu_numero: str = ""
    beneficiario_nome: str = ""
    beneficiario_cnpj: str = ""


@dataclass(frozen=True)
class Leitura:
    metodo: str  # "texto", "ocr" ou "nenhum"
    campos: Campos = field(default_factory=Campos)
    problemas: list[str] = field(default_factory=list)
    tratamento: str = ""


def _extrair_linha_digitavel(texto: str) -> str:
    encontradas = set()
    for linha in texto.splitlines():
        inicio = INICIO_DA_LINHA.search(linha)
        if not inicio:
            continue
        # Remove só os separadores. Uma letra no meio invalida a leitura.
        numeros = re.sub(r"[ .,]", "", linha[inicio.start() :])
        if re.fullmatch(r"[0-9]{47}", numeros):
            encontradas.add(numeros)
    return encontradas.pop() if len(encontradas) == 1 else ""


def _extrair_vencimento(texto: str) -> date | None:
    datas = set(DATA.findall(texto))
    if len(datas) != 1:  # nenhuma ou mais de uma: não dá para saber qual é
        return None
    try:
        return datetime.strptime(datas.pop(), "%d/%m/%Y").date()
    except ValueError:
        return None


def extrair_campos(texto: str) -> Campos:
    documentos = set(DOCUMENTO_E_VALOR.findall(texto))
    seu_numero, valor = documentos.pop() if len(documentos) == 1 else ("", "")

    # O CNPJ do beneficiário divide a linha com o vencimento; o do pagador, não.
    nome = cnpj = ""
    for linha in texto.splitlines():
        achado = CNPJ.search(linha)
        if achado and DATA.search(linha, achado.end()):
            cnpj = "".join(achado.groups())
            nome = re.sub(r"\s*CNPJ\s*$", "", linha[: achado.start()]).strip()
            break
    return Campos(
        linha_digitavel=_extrair_linha_digitavel(texto),
        valor=Decimal(valor.replace(".", "").replace(",", ".")) if valor else None,
        vencimento=_extrair_vencimento(texto),
        seu_numero=seu_numero,
        beneficiario_nome=nome,
        beneficiario_cnpj=cnpj,
    )


def conferir(campos: Campos) -> list[str]:
    """Compara as partes do boleto entre si e devolve os motivos para revisão."""
    problemas = []
    dados = None
    if not campos.linha_digitavel:
        problemas.append("linha digitável não encontrada")
    else:
        try:
            dados = ler_codigo_barras(linha_para_codigo(campos.linha_digitavel))
        except CodigoInvalido as erro:
            problemas.append(str(erro))

    if campos.valor is None:
        problemas.append("valor impresso não encontrado")
    elif dados and dados.valor != campos.valor:
        problemas.append(
            f"valor impresso ({campos.valor}) diferente da linha digitável ({dados.valor})"
        )
    if campos.vencimento is None:
        problemas.append("vencimento impresso não encontrado")
    elif dados and dados.vencimento != campos.vencimento:
        problemas.append(
            f"vencimento impresso ({campos.vencimento:%d/%m/%Y}) diferente da linha digitável "
            f"({dados.vencimento:%d/%m/%Y})"
        )
    if not campos.seu_numero:
        problemas.append("número do documento não encontrado")
    if not campos.beneficiario_cnpj:
        problemas.append("CNPJ do beneficiário não encontrado")
    return problemas


def _ler_imagem(pagina: Image.Image) -> Leitura:
    melhor = None
    for nome, imagem in tratamentos(pagina):
        try:
            campos = extrair_campos(reconhecer_texto(imagem))
        except RuntimeError as erro:
            if "timeout" not in str(erro).lower():
                raise
            leitura = Leitura("ocr", problemas=["o OCR passou do tempo limite"], tratamento=nome)
        else:
            leitura = Leitura("ocr", campos, conferir(campos), nome)
        if not leitura.problemas:
            return leitura
        if melhor is None or len(leitura.problemas) < len(melhor.problemas):
            melhor = leitura
    return melhor


def ler_pdf(conteudo: bytes) -> Leitura:
    try:
        documento = pypdfium2.PdfDocument(conteudo)
    except pypdfium2.PdfiumError:
        return Leitura("nenhum", problemas=["o PDF não pôde ser aberto"])
    try:
        if len(documento) != 1:
            return Leitura(
                "nenhum", problemas=[f"o PDF tem {len(documento)} páginas, o esperado é 1"]
            )
        try:
            with pdfplumber.open(BytesIO(conteudo)) as pdf:
                texto = pdf.pages[0].extract_text()
        except PdfminerException:
            texto = ""  # a página abre como imagem, então ainda dá para tentar o OCR
        if texto.strip():
            campos = extrair_campos(texto)
            return Leitura("texto", campos, conferir(campos))
        pagina = documento[0]
        escala = min(RESOLUCAO / 72, MAIOR_LADO / max(pagina.get_size()))
        return _ler_imagem(pagina.render(scale=escala).to_pil().convert("L"))
    finally:
        documento.close()
