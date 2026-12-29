"""O README não pode prometer um número ou um arquivo que não existe."""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
README = (RAIZ / "README.md").read_text(encoding="utf-8")
RELATORIO = (RAIZ / "docs" / "avaliacao.md").read_text(encoding="utf-8")


def celulas(texto, inicio):
    """As células da única linha de tabela que começa com esse texto."""
    linhas = [linha for linha in texto.splitlines() if linha.startswith(f"| {inicio} |")]
    assert len(linhas) == 1, (inicio, linhas)
    return [celula.strip() for celula in linhas[0].strip("|").split("|")][1:]


def secao(texto, titulo):
    return re.split(r"^#+ ", texto.split(titulo, 1)[1], maxsplit=1, flags=re.M)[0]


def sem_total(celula):
    return re.sub(r" de \d+", "", celula)


def test_arquivos_citados_existem():
    links = re.findall(r"\]\((?!https?://|#)([^)]+)\)", README)
    assert "docs/avaliacao.md" in links
    assert [link for link in links if not (RAIZ / link).exists()] == []


def test_leitura_e_conciliacao_iguais_ao_relatorio():
    for no_readme, no_relatorio in (
        ("Boletos com texto no PDF, lidos", "Com texto no PDF"),
        ("Boletos escaneados, lidos por OCR", "Escaneados (OCR)"),
    ):
        certos = celulas(RELATORIO, no_relatorio)[0]
        assert celulas(README, no_readme) == [certos.split(" (")[0]]

    assert celulas(README, "Boletos aceitos com dado errado") == celulas(
        RELATORIO, "Boletos aceitos com dado errado"
    )
    assert celulas(README, "Pagamentos conciliados indevidamente") == celulas(
        RELATORIO, "Casos conciliados indevidamente"
    )
    iguais = re.search(r"Iguais ao gabarito: (\d+ de \d+)", RELATORIO)[1]
    assert celulas(README, "Situações iguais ao gabarito") == [iguais]


def test_categorias_iguais_ao_relatorio():
    teste = secao(RELATORIO, "### Teste: setembro a dezembro\n")
    nomes = ("Palavras-chave", "Consulta ao histórico", "gemini-3.5-flash-lite")
    versoes = [celulas(teste, nome) for nome in nomes]

    for coluna, no_readme in enumerate(
        ("Sugestões certas", "Enviadas para revisão", "Categorias erradas aprovadas")
    ):
        esperado = [sem_total(versao[coluna]) for versao in versoes]
        assert celulas(README, no_readme) == esperado

    custo = secao(RELATORIO, "## Custo e tempo\n")
    palavras, modelo = (celulas(custo, f"Categoria, {nome}")[1] for nome in nomes[::2])
    # A consulta não chama nenhum serviço, então não aparece na tabela de custo do relatório.
    assert celulas(README, "Custo por 100 contas") == [palavras, "0", modelo]
