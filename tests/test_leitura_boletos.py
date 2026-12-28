from dataclasses import replace
from datetime import date
from decimal import Decimal
from random import Random

import pytest
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction

from apps.boletos.codigos import codigo_para_linha
from apps.boletos.leitura import conferir, extrair_campos, ler_pdf
from apps.boletos.models import Boleto
from apps.boletos.servico import registrar_boleto
from apps.financeiro.models import ContaAPagar
from gerador.arquivos import gravar_csvs
from gerador.dados import Problema, gerar
from gerador.pdfs import criar_boleto, estragar, gravar_boletos

DADOS = gerar(2026)
NORMAL = next(c for c in DADOS.contas if c.problema is None)
RUINS = [c for c in DADOS.contas if c.problema == Problema.PDF_RUIM]

TEXTO = """Banco Fictício 999 99990.00319 00000.000315 13675.735255 4 14940000663137
Beneficiário Vencimento
Propagândula Mídia Ltda CNPJ 49.014.429/0001-38 01/07/2026
Número do documento Nosso número Valor do documento
CP202600031 000310000000031 6.631,37
Pagador
Comércio Exemplar Fictício Ltda CNPJ 78.695.681/0001-30
"""


def pdf(conta, **mudancas):
    beneficiario = DADOS.fornecedores[conta.fornecedor_id - 1]
    return criar_boleto(replace(conta, **mudancas), beneficiario, DADOS.pagador)


@pytest.fixture
def contas(db, tmp_path):
    gravar_csvs(DADOS, tmp_path / "csv")
    call_command("importar_csvs", tmp_path / "csv", verbosity=0)


# Extração do texto


def test_extrai_todos_os_campos():
    campos = extrair_campos(TEXTO)

    assert campos.linha_digitavel == "99990003190000000031513675735255414940000663137"
    assert campos.valor == Decimal("6631.37")
    assert campos.vencimento == date(2026, 7, 1)
    assert campos.seu_numero == "CP202600031"
    assert campos.beneficiario_nome == "Propagândula Mídia Ltda"
    assert campos.beneficiario_cnpj == "49014429000138"
    assert conferir(campos) == []


def test_junta_numeros_que_o_ocr_separou():
    texto = TEXTO.replace("14940000663137", "149400006 63137").replace("0001-38", "0001 -38")
    texto = texto.replace("000310000000031", "0003100000000 31")
    assert extrair_campos(texto) == extrair_campos(TEXTO)


@pytest.mark.parametrize(
    ("antes", "depois", "motivo"),
    [
        ("99990.00319", "99990.00318", "campo 1"),
        ("4 14940000663137", "5 14940000663137", "Dígito geral"),
        ("4 14940000663137", "4 1494000066313", "linha digitável não encontrada"),
        ("4 14940000663137", "4 149400006631S7", "linha digitável não encontrada"),
        (" 6.631,37", " 6.631,38", "valor impresso"),
        (" 6.631,37", "", "valor impresso não encontrado"),
        ("01/07/2026", "02/07/2026", "vencimento impresso"),
        ("01/07/2026", "31/02/2026", "vencimento impresso não encontrado"),
        ("49.014.429/0001-38 01/07/2026", "01/07/2026", "CNPJ"),
    ],
)
def test_conferencia_aponta_o_motivo(antes, depois, motivo):
    assert antes in TEXTO
    problemas = conferir(extrair_campos(TEXTO.replace(antes, depois)))
    assert motivo in "; ".join(problemas)


def test_duas_datas_diferentes_nao_sao_escolhidas_em_silencio():
    campos = extrair_campos(TEXTO + "Emissão 01/06/2026\n")
    assert campos.vencimento is None


def test_cnpj_do_pagador_nao_e_confundido_com_o_do_beneficiario():
    # O OCR falhou no CNPJ do beneficiário e na palavra "Pagador".
    texto = TEXTO.replace("49.014.429/0001-38", "49.0l4.429/0001-38").replace("Pagador", "Pagacor")
    campos = extrair_campos(texto)

    assert campos.beneficiario_cnpj == ""
    assert conferir(campos) == ["CNPJ do beneficiário não encontrado"]


# Leitura dos PDFs


def test_pdf_digital_e_lido_pelo_texto():
    leitura = ler_pdf(pdf(NORMAL))

    assert leitura.metodo == "texto"
    assert leitura.problemas == []
    assert leitura.campos.linha_digitavel == codigo_para_linha(NORMAL.codigo_barras)
    assert leitura.campos.valor == NORMAL.valor
    assert leitura.campos.vencimento == NORMAL.vencimento
    assert leitura.campos.seu_numero == NORMAL.seu_numero


def test_pdf_escaneado_usa_ocr():
    leitura = ler_pdf(estragar(pdf(NORMAL), Random(1)))

    assert leitura.metodo == "ocr"
    assert leitura.problemas or leitura.campos.valor == NORMAL.valor


@pytest.mark.parametrize("conteudo", [b"", b"isto nao e um pdf", b"%PDF-1.4 quebrado"])
def test_pdf_corrompido_tem_motivo(conteudo):
    leitura = ler_pdf(conteudo)
    assert leitura.metodo == "nenhum"
    assert "não pôde ser aberto" in leitura.problemas[0]


# Registro no banco


def test_boleto_correto_fica_lido_e_ligado_a_conta(contas):
    boleto, novo = registrar_boleto("a.pdf", pdf(NORMAL))

    assert novo
    assert boleto.situacao == Boleto.Situacao.LIDO
    assert boleto.motivos == []
    assert boleto.conta.codigo == NORMAL.id
    assert boleto.codigo_barras == NORMAL.codigo_barras
    assert len(boleto.hash_sha256) == 64


def test_ler_o_mesmo_pdf_duas_vezes_nao_duplica(contas):
    primeiro, _ = registrar_boleto("a.pdf", pdf(NORMAL))
    segundo, novo = registrar_boleto("outro_nome.pdf", pdf(NORMAL))
    assert (segundo.pk, novo) == (primeiro.pk, False)
    assert Boleto.objects.count() == 1


@pytest.mark.parametrize(
    ("mudancas", "motivo"),
    [
        ({"valor": NORMAL.valor + 1}, "valor impresso"),
        ({"vencimento": date(2026, 12, 25)}, "vencimento impresso"),
        ({"seu_numero": "CP999999999"}, "nenhuma conta"),
    ],
)
def test_divergencia_vai_para_revisao_com_o_motivo(contas, mudancas, motivo):
    boleto, _ = registrar_boleto("a.pdf", pdf(NORMAL, **mudancas))
    assert boleto.situacao == Boleto.Situacao.REVISAO
    assert motivo in "; ".join(boleto.motivos)


def test_boleto_que_nao_combina_com_a_conta_vai_para_revisao(contas):
    outra = next(c for c in DADOS.contas if c.fornecedor_id != NORMAL.fornecedor_id)
    boleto, _ = registrar_boleto("a.pdf", pdf(outra, seu_numero=NORMAL.seu_numero))

    motivos = "; ".join(boleto.motivos)
    assert boleto.situacao == Boleto.Situacao.REVISAO
    assert "valor diferente da conta" in motivos
    assert "beneficiário diferente" in motivos


def test_segundo_boleto_para_a_mesma_conta_vai_para_revisao(contas):
    registrar_boleto("a.pdf", pdf(NORMAL))
    segundo, _ = registrar_boleto("b.pdf", pdf(NORMAL, descricao="Segunda via"))
    assert segundo.situacao == Boleto.Situacao.REVISAO
    assert "já tem boleto lido" in segundo.motivos[0]


def test_copias_de_boleto_duplicado_sao_lidas(contas):
    copia = next(c for c in DADOS.contas if c.problema == Problema.DUPLICADO)
    grupo = [c for c in DADOS.contas if c.codigo_barras == copia.codigo_barras]
    boletos = [registrar_boleto(c.boleto, pdf(c))[0] for c in grupo]

    assert [b.situacao for b in boletos] == [Boleto.Situacao.LIDO] * 2
    assert boletos[0].codigo_barras == boletos[1].codigo_barras
    assert boletos[0].conta != boletos[1].conta


def test_pdf_corrompido_e_registrado_para_revisao(contas):
    boleto, _ = registrar_boleto("ruim.pdf", b"nada")
    assert boleto.situacao == Boleto.Situacao.REVISAO
    assert boleto.motivos


def test_banco_recusa_boleto_lido_sem_conta(db):
    with pytest.raises(IntegrityError), transaction.atomic():
        Boleto.objects.create(
            arquivo="a.pdf", hash_sha256="0" * 64, metodo="texto", situacao="lido"
        )


@pytest.mark.parametrize("conta", RUINS, ids=lambda conta: conta.boleto)
def test_escaneado_nunca_fica_errado_sem_aviso(contas, conta):
    conteudo = estragar(pdf(conta), Random(f"{DADOS.semente}-{conta.id}"))
    boleto, _ = registrar_boleto(conta.boleto, conteudo)
    assert boleto.metodo == Boleto.Metodo.OCR
    if boleto.situacao == Boleto.Situacao.LIDO:
        assert boleto.conta.codigo == conta.id
        assert boleto.codigo_barras == conta.codigo_barras
        assert (boleto.valor, boleto.vencimento) == (conta.valor, conta.vencimento)
    else:
        assert boleto.motivos


# Comando e admin


def test_comando_le_a_pasta_e_pode_repetir(contas, tmp_path, capsys):
    normais = [c.boleto for c in DADOS.contas if c.problema is None][:3]
    gravar_boletos(DADOS, tmp_path / "pdfs", somente=set(normais))
    (tmp_path / "pdfs" / "quebrado.pdf").write_bytes(b"nada")

    call_command("ler_boletos", tmp_path / "pdfs")
    assert "3 lidos, 1 em revisão, 0 já processados" in capsys.readouterr().out
    call_command("ler_boletos", tmp_path / "pdfs")
    assert "0 lidos, 0 em revisão, 4 já processados" in capsys.readouterr().out
    assert Boleto.objects.count() == 4


def test_comando_exige_contas_e_pasta_com_pdfs(db, tmp_path):
    with pytest.raises(CommandError, match="Importe as contas"):
        call_command("ler_boletos", tmp_path)


def test_comando_recusa_pasta_vazia(contas, tmp_path):
    with pytest.raises(CommandError, match="Nenhum PDF"):
        call_command("ler_boletos", tmp_path / "csv")


def test_boletos_no_admin_sao_somente_leitura(admin_client, contas):
    boleto, _ = registrar_boleto("a.pdf", pdf(NORMAL))
    base = "/admin/boletos/boleto/"
    assert admin_client.get(base, {"situacao__exact": "lido", "q": "a"}).status_code == 200
    assert admin_client.get(f"{base}{boleto.pk}/change/").status_code == 200
    assert admin_client.post(f"{base}{boleto.pk}/delete/", {"post": "yes"}).status_code == 403


def test_conta_nao_pode_ser_excluida_no_admin(admin_client, contas):
    conta = ContaAPagar.objects.first()
    base = "/admin/financeiro/contaapagar/"
    assert admin_client.post(f"{base}{conta.pk}/delete/", {"post": "yes"}).status_code == 403
    dados = {"action": "delete_selected", "_selected_action": [conta.pk], "post": "yes"}
    admin_client.post(base, dados)
    assert ContaAPagar.objects.filter(pk=conta.pk).exists()
