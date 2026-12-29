"""Uso: python -m avaliacao [--dados dados] [--saida docs/avaliacao.md]"""

import argparse
import os
from pathlib import Path

import django


def main(argumentos: list[str] | None = None) -> None:
    opcoes = argparse.ArgumentParser(description="Compara o sistema com o gabarito.")
    opcoes.add_argument("--dados", type=Path, default=Path("dados"))
    opcoes.add_argument("--saida", type=Path, default=Path("docs/avaliacao.md"))
    escolhas = opcoes.parse_args(argumentos)

    gabarito = escolhas.dados / "gabarito" / "gabarito.csv"
    if not gabarito.exists():
        raise SystemExit(f"{gabarito} não existe. Crie os dados antes, com python -m gerador.")

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    django.setup()
    # Importados aqui porque dependem do Django já configurado.
    from apps.financeiro.models import ContaAPagar
    from avaliacao.gabarito import ler_gabarito
    from avaliacao.relatorio import montar

    casos = ler_gabarito(gabarito)
    esperadas = {caso.conta for caso in casos if caso.conta is not None}
    if set(ContaAPagar.objects.values_list("codigo", flat=True)) != esperadas:
        raise SystemExit("As contas do banco não são as do gabarito. Rode importar_csvs antes.")

    escolhas.saida.write_text(montar(casos), encoding="utf-8", newline="\n")
    print(f"Relatório gravado em {escolhas.saida}")


if __name__ == "__main__":
    main()
