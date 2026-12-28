"""Uso: python -m gerador [--semente 2026] [--saida dados]"""

import argparse
from pathlib import Path

from gerador.arquivos import gravar_csvs
from gerador.dados import gerar
from gerador.pdfs import gravar_boletos
from gerador.retorno import gravar_retornos


def main() -> None:
    opcoes = argparse.ArgumentParser(description="Gera os dados fictícios do Concilia.")
    opcoes.add_argument("--semente", type=int, default=2026)
    opcoes.add_argument("--saida", type=Path, default=Path("dados"))
    argumentos = opcoes.parse_args()

    dados = gerar(argumentos.semente)
    gravar_csvs(dados, argumentos.saida)
    gravar_boletos(dados, argumentos.saida / "boletos")
    retornos = gravar_retornos(dados, argumentos.saida / "retorno")
    print(
        f"{len(dados.fornecedores)} fornecedores, {len(dados.contas)} contas e boletos, "
        f"{retornos} retornos em {argumentos.saida}/ (semente {argumentos.semente})"
    )


if __name__ == "__main__":
    main()
