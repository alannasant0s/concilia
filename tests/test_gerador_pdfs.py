from random import Random

import pypdfium2
import pytest

from apps.boletos.codigos import codigo_para_linha, formatar_linha
from gerador.dados import Problema, gerar
from gerador.pdfs import AVISO, gravar_boletos

pytestmark = pytest.mark.xdist_group("pdfs")


def texto_do_pdf(caminho):
    pdf = pypdfium2.PdfDocument(caminho)
    assert len(pdf) == 1
    texto = pdf[0].get_textpage().get_text_range()
    pdf.close()
    return texto


@pytest.fixture(scope="module")
def dados():
    return gerar(2026)


@pytest.fixture(scope="module")
def pasta(dados, tmp_path_factory):
    destino = tmp_path_factory.mktemp("boletos")
    gravar_boletos(dados, destino)
    return destino


def test_um_pdf_por_conta(dados, pasta):
    assert {p.name for p in pasta.iterdir()} == {c.boleto for c in dados.contas}


def test_pdfs_digitais_trazem_todos_os_campos(dados, pasta):
    nomes = {f.id: f.nome for f in dados.fornecedores}
    for conta in dados.contas:
        if conta.problema == Problema.PDF_RUIM:
            continue
        texto = texto_do_pdf(pasta / conta.boleto)
        inteiro, centavos = f"{conta.valor:.2f}".split(".")
        valor = f"{int(inteiro):,}".replace(",", ".") + "," + centavos
        esperados = [
            AVISO,
            conta.seu_numero,
            nomes[conta.fornecedor_id],
            conta.descricao,
            formatar_linha(codigo_para_linha(conta.codigo_barras)),
            f"{conta.vencimento:%d/%m/%Y}",
            valor,
        ]
        for esperado in esperados:
            assert esperado in texto, (conta.boleto, esperado)


def test_todo_pdf_diz_que_e_ficticio(dados, pasta):
    # Nos escaneados o aviso impresso virou imagem, mas o título do arquivo também o traz.
    for conta in dados.contas:
        pdf = pypdfium2.PdfDocument(pasta / conta.boleto)
        titulo = pdf.get_metadata_value("Title")
        pdf.close()
        assert titulo == AVISO, conta.boleto


def test_pdfs_ruins_tem_so_imagem(dados, pasta):
    ruins = [c for c in dados.contas if c.problema == Problema.PDF_RUIM]
    assert len(ruins) == 16
    for conta in ruins:
        assert texto_do_pdf(pasta / conta.boleto).strip() == ""


def test_mesma_semente_gera_pdfs_identicos(dados, pasta, tmp_path):
    ruins = [c for c in dados.contas if c.problema == Problema.PDF_RUIM][:3]
    digitais = Random(1).sample([c for c in dados.contas if c not in ruins], 10)
    amostra = ruins + digitais
    gravar_boletos(gerar(2026), tmp_path, somente={c.boleto for c in amostra})
    for conta in amostra:
        assert (tmp_path / conta.boleto).read_bytes() == (pasta / conta.boleto).read_bytes()
