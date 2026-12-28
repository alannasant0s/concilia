import csv
from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction

from apps.financeiro.importacao import ErroImportacao, importar_arquivo
from apps.financeiro.models import CategoriaContabil, ContaAPagar, Fornecedor, Importacao
from gerador.arquivos import gravar_csvs
from gerador.dados import gerar

pytestmark = pytest.mark.django_db

Tipo = Importacao.Tipo
FORNECEDORES = "id,nome,cnpj\n1,Zumbrelix Ltda,11222333000100\n2,Vorlix Ltda,44555666000100\n"
CABECALHO = "id,fornecedor_id,descricao,valor,vencimento,seu_numero\n"
CONTA_1 = "1,1,Aluguel,1234.56,2026-01-10,CP1\n"
CONTA_2 = "2,2,Frete,0.10,2026-02-10,CP2\n"


def importar(tipo, texto, nome="arquivo.csv"):
    return importar_arquivo(tipo, nome, texto.encode())


@pytest.fixture
def fornecedores():
    importar(Tipo.FORNECEDORES, FORNECEDORES)


@pytest.fixture(scope="module")
def pasta(tmp_path_factory):
    destino = tmp_path_factory.mktemp("dados")
    gravar_csvs(gerar(2026), destino)
    return destino


def contar():
    modelos = (Fornecedor, CategoriaContabil, ContaAPagar, Importacao)
    return [modelo.objects.count() for modelo in modelos]


def test_importar_duas_vezes_nao_duplica(pasta, capsys):
    call_command("importar_csvs", pasta)
    assert contar() == [40, 15, 500, 3]

    call_command("importar_csvs", pasta)
    assert contar() == [40, 15, 500, 3]
    assert capsys.readouterr().out.count("já importado") == 3


def test_valores_chegam_ao_banco_iguais_ao_csv(pasta):
    call_command("importar_csvs", pasta)
    with open(pasta / "contas_a_pagar.csv", encoding="utf-8", newline="") as arquivo:
        for linha in csv.DictReader(arquivo):
            conta = ContaAPagar.objects.get(codigo=linha["id"])
            assert isinstance(conta.valor, Decimal)
            assert str(conta.valor) == linha["valor"]
            assert str(conta.vencimento) == linha["vencimento"]
            assert conta.seu_numero == linha["seu_numero"]
            assert conta.descricao == linha["descricao"]


def test_arquivo_com_contas_antigas_e_novas_inclui_so_as_novas(fornecedores):
    importar(Tipo.CONTAS, CABECALHO + CONTA_1)
    resultado = importar(Tipo.CONTAS, CABECALHO + CONTA_1 + CONTA_2)

    assert (resultado.importacao.linhas_lidas, resultado.importacao.linhas_novas) == (2, 1)
    assert ContaAPagar.objects.count() == 2


@pytest.mark.parametrize(
    ("linha", "motivo"),
    [
        ("2,2,Frete,10,2026-02-10,CP2", "valor"),
        ('2,2,Frete,"10,50",2026-02-10,CP2', "valor"),
        ("2,2,Frete,-1.00,2026-02-10,CP2", "valor"),
        ("2,2,Frete,0.00,2026-02-10,CP2", "valor"),
        ("2,2,Frete,NaN,2026-02-10,CP2", "valor"),
        ("2,2,Frete,1.00,10/02/2026,CP2", "vencimento"),
        ("2,2,Frete,1.00,2026-02-30,CP2", "vencimento"),
        ("2,9,Frete,1.00,2026-02-10,CP2", "fornecedor 9"),
        ("x,2,Frete,1.00,2026-02-10,CP2", "id"),
        ("2,2,,1.00,2026-02-10,CP2", "descricao"),
        ("2,2,Frete,1.00,2026-02-10," + "9" * 21, "seu_numero"),
        ("2,2,Frete,1.00,2026-02-10", "colunas"),
        ("2,2,Frete,1.00,2026-02-10,CP2,sobra", "colunas"),
        ("1,2,Frete,1.00,2026-02-10,CP2", "repetido"),
        ("2,2,Frete,1.00,2026-02-10,CP1", "repetido"),
    ],
)
def test_linha_invalida_recusa_o_arquivo_inteiro(fornecedores, linha, motivo):
    with pytest.raises(ErroImportacao) as erro:
        importar(Tipo.CONTAS, CABECALHO + CONTA_1 + linha + "\n")

    assert "linha 3" in str(erro.value)
    assert motivo in str(erro.value)
    assert ContaAPagar.objects.count() == 0
    assert not Importacao.objects.filter(tipo=Tipo.CONTAS).exists()


@pytest.mark.parametrize("cnpj", ["1122233300010", "11.222.333/0001-00", "1122233300010X"])
def test_cnpj_em_formato_invalido_e_recusado(cnpj):
    with pytest.raises(ErroImportacao, match="cnpj"):
        importar(Tipo.FORNECEDORES, f"id,nome,cnpj\n1,Zumbrelix,{cnpj}\n")


def test_cnpj_com_letras_e_aceito_como_texto():
    importar(Tipo.FORNECEDORES, "id,nome,cnpj\n1,Zumbrelix,0AB12CD3000199\n")
    assert Fornecedor.objects.get().cnpj == "0AB12CD3000199"


@pytest.mark.parametrize(
    "conteudo",
    [b"", b"id,nome\n1,X\n", b"id,nome,cnpj\n", b"id,nome,cnpj,extra\n", b"id,nome,cnpj\n1,\xe9,1"],
)
def test_arquivo_sem_estrutura_valida_e_recusado(conteudo):
    with pytest.raises(ErroImportacao):
        importar_arquivo(Tipo.FORNECEDORES, "fornecedores.csv", conteudo)
    assert Importacao.objects.count() == 0


def test_conta_que_volta_diferente_e_recusada_e_nao_sobrescreve(fornecedores):
    importar(Tipo.CONTAS, CABECALHO + CONTA_1)
    with pytest.raises(ErroImportacao) as erro:
        importar(Tipo.CONTAS, CABECALHO + CONTA_1.replace("1234.56", "1234.57") + CONTA_2)

    assert "1234.56" in str(erro.value) and "1234.57" in str(erro.value)
    assert ContaAPagar.objects.get().valor == Decimal("1234.56")


def test_seu_numero_de_outra_conta_ja_importada_e_recusado(fornecedores):
    importar(Tipo.CONTAS, CABECALHO + CONTA_1)
    with pytest.raises(ErroImportacao, match="seu_numero"):
        importar(Tipo.CONTAS, CABECALHO + CONTA_2.replace("CP2", "CP1"))


def test_banco_recusa_repeticao_e_valor_negativo_sem_passar_pela_importacao(fornecedores):
    base = {
        "fornecedor": Fornecedor.objects.first(),
        "descricao": "X",
        "vencimento": date(2026, 1, 1),
    }
    ContaAPagar.objects.create(codigo=1, valor=Decimal("1.00"), seu_numero="CP1", **base)
    for codigo, valor, seu_numero in [(2, "1.00", "CP1"), (1, "1.00", "CP2"), (2, "-1.00", "CP2")]:
        with pytest.raises(IntegrityError), transaction.atomic():
            ContaAPagar.objects.create(
                codigo=codigo, valor=Decimal(valor), seu_numero=seu_numero, **base
            )


def test_importacao_registra_quem_importou(pasta):
    get_user_model().objects.create_user("revisora")
    call_command("importar_csvs", pasta, usuario="revisora")
    registro = Importacao.objects.get(tipo=Tipo.CONTAS)

    assert registro.usuario.username == "revisora"
    assert registro.nome_arquivo == "contas_a_pagar.csv"
    assert len(registro.hash_sha256) == 64
    assert registro.linhas_novas == 500


def test_comando_explica_o_erro(pasta, tmp_path):
    with pytest.raises(CommandError, match="não encontrado"):
        call_command("importar_csvs", tmp_path)
    with pytest.raises(CommandError, match="ninguem"):
        call_command("importar_csvs", pasta, usuario="ninguem")


def test_telas_do_admin(admin_client, pasta):
    call_command("importar_csvs", pasta)
    for modelo in ("fornecedor", "categoriacontabil", "contaapagar", "importacao"):
        resposta = admin_client.get(f"/admin/financeiro/{modelo}/", {"q": "a"})
        assert resposta.status_code == 200, modelo


def test_historico_de_importacoes_e_somente_leitura(admin_client, pasta):
    call_command("importar_csvs", pasta)
    registro = Importacao.objects.first()
    base = "/admin/financeiro/importacao/"

    assert admin_client.get(f"{base}{registro.pk}/change/").status_code == 200
    assert admin_client.post(f"{base}{registro.pk}/change/", {}).status_code == 403
    assert admin_client.get(f"{base}add/").status_code == 403
    assert admin_client.post(f"{base}{registro.pk}/delete/", {"post": "yes"}).status_code == 403
    assert Importacao.objects.count() == 3
