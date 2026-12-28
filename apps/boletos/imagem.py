"""Prepara a página escaneada e lê o texto com o Tesseract."""

from collections.abc import Iterator

import pytesseract
from PIL import Image, ImageFilter, ImageOps

TEMPO_LIMITE = 60  # segundos por leitura
CONFIGURACAO = "--psm 6"  # trata a página como um bloco único de texto
ANGULO_MAXIMO = 5


def _nitidez_das_linhas(imagem: Image.Image, angulo: float) -> int:
    """Com o texto reto, linhas escuras e claras se alternam e a diferença entre elas é maior."""
    girada = imagem.rotate(angulo, fillcolor=255)
    medias = girada.resize((1, girada.height), Image.Resampling.BOX).tobytes()
    return sum((a - b) ** 2 for a, b in zip(medias, medias[1:], strict=False))


def endireitar(imagem: Image.Image) -> Image.Image:
    menor = ImageOps.autocontrast(imagem.resize((800, 800 * imagem.height // imagem.width)))
    melhor = 0.0
    for passo in (1.0, 0.2):
        alcance = ANGULO_MAXIMO if passo == 1.0 else 1
        quantidade = round(alcance / passo)
        angulos = [melhor + n * passo for n in range(-quantidade, quantidade + 1)]
        melhor = max(angulos, key=lambda angulo: _nitidez_das_linhas(menor, angulo))
    return imagem.rotate(melhor, resample=Image.Resampling.BICUBIC, fillcolor=255)


def tratamentos(pagina: Image.Image) -> Iterator[tuple[str, Image.Image]]:
    """Do mais simples ao mais forte. Só passa ao próximo quando a leitura anterior falha."""
    reta = endireitar(pagina)
    yield "endireitada", reta
    limpa = ImageOps.autocontrast(reta.filter(ImageFilter.MedianFilter(3)), cutoff=1)
    yield "sem ruído", limpa
    yield "preto e branco", limpa.point(lambda tom: 255 if tom > 150 else 0)
    yield "original", pagina


def reconhecer_texto(imagem: Image.Image) -> str:
    return pytesseract.image_to_string(
        imagem, lang="por", config=CONFIGURACAO, timeout=TEMPO_LIMITE
    )
