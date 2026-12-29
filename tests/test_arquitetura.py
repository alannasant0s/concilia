"""As dependências entre os módulos. Uma seta nova precisa ser uma decisão, não um acidente."""

import ast
from pathlib import Path

PERMITIDAS = {
    "financeiro": set(),
    "cnab": set(),
    "boletos": {"financeiro"},
    "conciliacao": {"boletos", "cnab", "financeiro"},
    "categorizacao": {"financeiro"},
}


def importados(arquivo):
    for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
        if isinstance(no, ast.ImportFrom) and no.module:
            yield no.module
            yield from (f"{no.module}.{nome.name}" for nome in no.names)
        elif isinstance(no, ast.Import):
            yield from (nome.name for nome in no.names)


def test_modulos_so_dependem_de_quem_podem():
    assert {p.name for p in Path("apps").iterdir() if (p / "apps.py").exists()} == set(PERMITIDAS)
    for modulo, permitidos in PERMITIDAS.items():
        for arquivo in Path("apps", modulo).rglob("*.py"):
            for nome in importados(arquivo):
                partes = nome.split(".")
                assert partes[0] not in {"avaliacao", "gerador", "tests"}, arquivo
                if partes[0] == "apps" and len(partes) > 1:
                    assert partes[1] in permitidos | {modulo}, f"{arquivo} importa {nome}"
