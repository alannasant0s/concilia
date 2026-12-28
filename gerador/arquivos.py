"""Grava os dados em CSV (UTF-8, vírgula como separador e ponto nos decimais)."""

import csv
from collections.abc import Iterable
from pathlib import Path

from gerador.catalogo import CATEGORIAS
from gerador.dados import Conta, Dados, Problema, Situacao


def _gravar(caminho: Path, cabecalho: list[str], linhas: Iterable[tuple]) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.writer(arquivo, lineterminator="\n")
        escritor.writerow(cabecalho)
        escritor.writerows(linhas)


def gravar_csvs(dados: Dados, destino: Path) -> None:
    _gravar(
        destino / "fornecedores.csv",
        ["id", "nome", "cnpj"],
        ((f.id, f.nome, f.cnpj) for f in dados.fornecedores),
    )
    _gravar(
        destino / "contas_a_pagar.csv",
        ["id", "fornecedor_id", "descricao", "valor", "vencimento", "seu_numero"],
        (
            (c.id, c.fornecedor_id, c.descricao, c.valor, c.vencimento, c.seu_numero)
            for c in dados.contas
        ),
    )
    _gravar(
        destino / "plano_de_contas.csv",
        ["codigo", "nome"],
        ((codigo, categoria.nome) for codigo, categoria in CATEGORIAS.items()),
    )
    _gravar_gabarito(dados, destino / "gabarito" / "gabarito.csv")


def _gravar_gabarito(dados: Dados, caminho: Path) -> None:
    pagamentos = {p.conta_id: p for p in dados.pagamentos if p.conta_id}

    def linha_da_conta(conta: Conta) -> tuple:
        pagamento = pagamentos.get(conta.id)
        return (
            conta.id,
            conta.boleto,
            conta.seu_numero,
            conta.codigo_barras,
            pagamento.valor_pago if pagamento else "",
            conta.situacao,
            conta.categoria,
            "sim" if conta.problema == Problema.DESCRICAO_VAGA else "nao",
            conta.problema or "",
        )

    linhas = [linha_da_conta(c) for c in dados.contas]
    linhas += [
        (
            "",
            "",
            p.seu_numero,
            p.codigo_barras,
            p.valor_pago,
            Situacao.SEM_CORRESPONDENCIA,
            "",
            "nao",
            Problema.SEM_CONTA,
        )
        for p in dados.pagamentos
        if p.conta_id is None
    ]
    _gravar(
        caminho,
        [
            "conta_id",
            "boleto",
            "seu_numero",
            "codigo_barras",
            "valor_pago",
            "situacao_correta",
            "categoria_correta",
            "revisar_categoria",
            "problema",
        ],
        linhas,
    )
