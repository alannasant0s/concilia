import csv
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Caso:
    conta: int | None  # None nos pagamentos extras, que não pertencem a nenhuma conta
    boleto: str
    seu_numero: str
    codigo_barras: str
    situacao: str
    categoria: str
    vaga: bool  # a descrição não permite saber a categoria, então o certo é revisar


def ler_gabarito(caminho: Path) -> list[Caso]:
    with caminho.open(encoding="utf-8-sig", newline="") as arquivo:
        return [
            Caso(
                conta=int(linha["conta_id"]) if linha["conta_id"] else None,
                boleto=linha["boleto"],
                seu_numero=linha["seu_numero"],
                codigo_barras=linha["codigo_barras"],
                situacao=linha["situacao_correta"],
                categoria=linha["categoria_correta"],
                vaga=linha["revisar_categoria"] == "sim",
            )
            for linha in csv.DictReader(arquivo)
        ]
