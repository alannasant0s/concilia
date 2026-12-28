"""Desenha os boletos em PDF e estraga alguns para simular documentos escaneados."""

from decimal import Decimal
from io import BytesIO
from pathlib import Path
from random import Random

import pypdfium2
from PIL import Image, ImageEnhance, ImageFilter
from reportlab.graphics.barcode.common import I2of5
from reportlab.lib.colors import HexColor, black
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from apps.boletos.codigos import codigo_para_linha, formatar_linha
from gerador.cnpj import formatar_cnpj
from gerador.dados import BANCO, Conta, Dados, Empresa, Problema

AVISO = "DOCUMENTO FICTÍCIO, SEM VALOR"
LARGURA, ALTURA = A4
ESQUERDA = 15 * mm
DIREITA = LARGURA - 15 * mm
COLUNA = 145 * mm  # início da coluna de vencimento e valor
CINZA = HexColor("#555555")
VERMELHO = HexColor("#B00020")
MARCA = HexColor("#E4E4E4")


def formatar_valor(valor: Decimal) -> str:
    return f"{valor:,.2f}".translate(str.maketrans(",.", ".,"))


def _novo_canvas(destino: BytesIO) -> Canvas:
    # invariant tira data e identificador do arquivo, para o PDF sair sempre igual.
    folha = Canvas(destino, pagesize=A4, invariant=1)
    folha.setTitle(AVISO)
    folha.setAuthor("Concilia, dados fictícios")
    return folha


def _campo(folha: Canvas, x: float, y: float, rotulo: str, texto: str, negrito=False) -> None:
    """Rótulo pequeno em cima e o conteúdo embaixo, como nas caixas de um boleto."""
    folha.setFillColor(CINZA)
    folha.setFont("Helvetica", 6.5)
    folha.drawString(x + 1.5 * mm, y + 6.3 * mm, rotulo)
    folha.setFillColor(black)
    folha.setFont("Helvetica-Bold" if negrito else "Helvetica", 9.5)
    folha.drawString(x + 1.5 * mm, y + 1.8 * mm, texto)


def _desenhar(folha: Canvas, conta: Conta, beneficiario: Empresa, pagador: Empresa) -> None:
    folha.setFillColor(VERMELHO)
    folha.setFont("Helvetica-Bold", 15)
    folha.drawCentredString(LARGURA / 2, ALTURA - 20 * mm, AVISO)
    folha.setFont("Helvetica", 8.5)
    folha.drawCentredString(
        LARGURA / 2, ALTURA - 26 * mm, "Gerado para testes do projeto Concilia. Não pague."
    )

    topo = ALTURA - 45 * mm
    folha.setFillColor(black)
    folha.setFont("Helvetica-Bold", 12)
    folha.drawString(ESQUERDA, topo + 2.5 * mm, "Banco Fictício")
    folha.drawString(50 * mm, topo + 2.5 * mm, BANCO)
    folha.setFont("Helvetica-Bold", 11)
    linha = formatar_linha(codigo_para_linha(conta.codigo_barras))
    folha.drawRightString(DIREITA, topo + 2.5 * mm, linha)
    folha.setLineWidth(1.2)
    folha.line(ESQUERDA, topo, DIREITA, topo)
    folha.setLineWidth(0.5)

    altura = 10 * mm
    linhas = [topo - altura * n for n in range(1, 5)]
    identificacao = f"{beneficiario.nome}  CNPJ {formatar_cnpj(beneficiario.cnpj)}"
    _campo(folha, ESQUERDA, linhas[0], "Beneficiário", identificacao)
    _campo(folha, COLUNA, linhas[0], "Vencimento", f"{conta.vencimento:%d/%m/%Y}", True)
    _campo(folha, ESQUERDA, linhas[1], "Endereço do beneficiário", beneficiario.endereco)
    _campo(folha, COLUNA, linhas[1], "Moeda", "R$")
    _campo(folha, ESQUERDA, linhas[2], "Número do documento", conta.seu_numero)
    _campo(folha, 80 * mm, linhas[2], "Nosso número", conta.codigo_barras[19:34])
    _campo(folha, COLUNA, linhas[2], "Valor do documento", formatar_valor(conta.valor), True)
    _campo(folha, ESQUERDA, linhas[3], "Descrição", conta.descricao)
    for y in linhas:
        folha.line(ESQUERDA, y, DIREITA, y)
    folha.line(COLUNA, topo, COLUNA, linhas[2])

    folha.setFillColor(MARCA)
    folha.setFont("Helvetica-Bold", 25)
    folha.drawCentredString(LARGURA / 2, linhas[3] - 19 * mm, AVISO)

    base = linhas[3] - 45 * mm
    folha.line(ESQUERDA, base + 10 * mm, DIREITA, base + 10 * mm)
    _campo(folha, ESQUERDA, base, "Pagador", f"{pagador.nome}  CNPJ {formatar_cnpj(pagador.cnpj)}")
    folha.line(ESQUERDA, base, DIREITA, base)

    folha.setFillColor(black)
    # 44 dígitos em cerca de 103 mm de largura por 13 mm de altura.
    barras = I2of5(
        conta.codigo_barras,
        barWidth=0.254 * mm,
        ratio=3,
        barHeight=13 * mm,
        checksum=0,
        bearers=0,
        quiet=0,
    )
    barras.drawOn(folha, ESQUERDA + 2 * mm, base - 17 * mm)
    folha.setFillColor(VERMELHO)
    folha.setFont("Helvetica-Bold", 9)
    folha.drawString(ESQUERDA + 2 * mm, base - 22 * mm, AVISO)


def criar_boleto(conta: Conta, beneficiario: Empresa, pagador: Empresa) -> bytes:
    destino = BytesIO()
    folha = _novo_canvas(destino)
    _desenhar(folha, conta, beneficiario, pagador)
    folha.save()
    return destino.getvalue()


def estragar(pdf: bytes, sorteio: Random) -> bytes:
    """Transforma a página em uma foto torta, borrada, com ruído e pouco contraste."""
    documento = pypdfium2.PdfDocument(pdf)
    resolucao = sorteio.randint(110, 170)
    imagem = documento[0].render(scale=resolucao / 72).to_pil().convert("L")
    documento.close()

    angulo = sorteio.choice((-1, 1)) * sorteio.uniform(0.8, 3.5)
    imagem = imagem.rotate(angulo, resample=Image.Resampling.BICUBIC, fillcolor=255)
    imagem = imagem.filter(ImageFilter.GaussianBlur(sorteio.uniform(0.3, 1.0)))
    imagem = ImageEnhance.Contrast(imagem).enhance(sorteio.uniform(0.55, 0.85))
    ruido = Image.frombytes("L", imagem.size, sorteio.randbytes(imagem.width * imagem.height))
    imagem = Image.blend(imagem, ruido, sorteio.uniform(0.08, 0.2))

    foto = BytesIO()
    imagem.save(foto, "JPEG", quality=sorteio.randint(35, 65))
    foto.seek(0)
    destino = BytesIO()
    folha = _novo_canvas(destino)
    folha.drawImage(ImageReader(foto), 0, 0, LARGURA, ALTURA)
    folha.save()
    return destino.getvalue()


def gravar_boletos(dados: Dados, destino: Path, somente: set[str] | None = None) -> None:
    destino.mkdir(parents=True, exist_ok=True)
    for conta in dados.contas:
        if somente is not None and conta.boleto not in somente:
            continue
        pdf = criar_boleto(conta, dados.fornecedores[conta.fornecedor_id - 1], dados.pagador)
        if conta.problema == Problema.PDF_RUIM:
            # Sorteio próprio de cada PDF: o resultado não depende da ordem de criação.
            pdf = estragar(pdf, Random(f"{dados.semente}-{conta.id}"))
        (destino / conta.boleto).write_bytes(pdf)
