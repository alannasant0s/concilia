"""Duas execuções ao mesmo tempo, em conexões separadas do PostgreSQL."""

from contextlib import contextmanager
from decimal import Decimal
from threading import Barrier, Event, Thread, current_thread

import pytest
from django.db import connection

from apps.boletos import servico as boletos
from apps.boletos.codigos import codigo_para_linha
from apps.boletos.leitura import Campos, Leitura
from apps.boletos.models import Boleto
from apps.cnab import servico as cnab
from apps.cnab.models import ArquivoRetorno, PagamentoRetorno
from apps.conciliacao import servico as conciliacao
from apps.conciliacao.models import Conciliacao
from apps.financeiro import importacao as csvs
from apps.financeiro.models import CategoriaContabil, Importacao
from gerador.retorno import montar_retorno
from tests.test_conciliacao import DADOS, VENCIMENTO, codigo, criar_conta, importar, pagamento

# As outras conexões só enxergam o que foi gravado de verdade.
pytestmark = pytest.mark.django_db(transaction=True)

ESPERA = 20  # segundos; só serve para um teste com defeito não travar os demais


@contextmanager
def em_paralelo(*funcoes):
    """Roda cada função em sua conexão. A lista recebe os resultados quando o bloco termina."""
    resultados = [None] * len(funcoes)

    def rodar(posicao, funcao):
        try:
            resultados[posicao] = funcao()
        except Exception as erro:
            resultados[posicao] = erro
        finally:
            connection.close()

    linhas = [Thread(target=rodar, args=par, name=str(par[0])) for par in enumerate(funcoes)]
    for linha in linhas:
        linha.start()
    yield resultados
    for linha in linhas:
        linha.join(ESPERA)
        assert not linha.is_alive()


@pytest.fixture
def juntos(monkeypatch):
    """Faz as duas execuções passarem juntas pela função, no pior momento possível."""

    def preparar(modulo, nome):
        encontro, original, passaram = Barrier(2, timeout=ESPERA), getattr(modulo, nome), set()

        def esperar(*args, **kwargs):
            resultado = original(*args, **kwargs)
            if current_thread().name not in passaram:  # uma segunda tentativa não espera ninguém
                passaram.add(current_thread().name)
                encontro.wait()
            return resultado

        monkeypatch.setattr(modulo, nome, esperar)

    return preparar


def alguem_espera_a_trava():
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT EXISTS (SELECT 1 FROM pg_locks JOIN pg_database d ON d.oid = database "
            "WHERE locktype = 'advisory' AND NOT granted AND datname = current_database())"
        )
        return cursor.fetchone()[0]


def test_conciliacao_antiga_nao_sobrescreve_a_nova(monkeypatch):
    criar_conta(1)
    importar(pagamento(1))
    leu, continuar = Event(), Event()

    class Lenta(conciliacao.Conciliador):
        def decidir(self):
            decisoes = super().decidir()
            if current_thread().name == "0":
                leu.set()
                continuar.wait(ESPERA)
            return decisoes

    def nova():
        # Começa depois que a antiga leu os dados, já com um segundo pagamento da mesma conta.
        leu.wait(ESPERA)
        importar(pagamento(1), sequencia=2)
        try:
            return conciliacao.conciliar()
        finally:
            continuar.set()

    monkeypatch.setattr(conciliacao, "Conciliador", Lenta)
    with em_paralelo(conciliacao.conciliar, nova) as resultados:
        leu.wait(ESPERA)
        # Com a trava, a nova espera a antiga. Sem ela, a nova termina e libera a antiga.
        while not continuar.wait(0.05):
            if alguem_espera_a_trava():
                continuar.set()

    assert not [r for r in resultados if isinstance(r, Exception)]
    situacoes = Conciliacao.objects.filter(atual=True).values_list("situacao", flat=True)
    assert list(situacoes) == [Conciliacao.Situacao.DUPLICIDADE] * 2


def test_mesmo_retorno_ao_mesmo_tempo(juntos):
    juntos(cnab, "ler_retorno")
    conteudo = montar_retorno(DADOS, [pagamento(1), pagamento(2)], 1).encode()

    def importar_retorno():
        return cnab.importar_retorno("1.ret", conteudo)[1]

    with em_paralelo(importar_retorno, importar_retorno) as novos:
        pass
    assert sorted(novos, key=str) == [False, True]
    assert (ArquivoRetorno.objects.count(), PagamentoRetorno.objects.count()) == (1, 2)


def test_mesmo_csv_ao_mesmo_tempo(juntos):
    juntos(csvs._Leitor, "ler")
    conteudo = b"codigo,nome\n3.01,Aluguel\n"

    def importar_csv():
        return csvs.importar_arquivo("plano_de_contas", "plano.csv", conteudo).ja_importado

    with em_paralelo(importar_csv, importar_csv) as repetidos:
        pass
    assert sorted(repetidos, key=str) == [False, True]
    assert (Importacao.objects.count(), CategoriaContabil.objects.count()) == (1, 1)


@pytest.fixture
def leitura_pronta(monkeypatch):
    """Troca a leitura do PDF por um resultado certo, igual ao da conta 1."""
    conta = criar_conta(1)
    Boleto.objects.all().delete()
    campos = Campos(
        linha_digitavel=codigo_para_linha(codigo(1)),
        valor=Decimal("100.00"),
        vencimento=VENCIMENTO,
        seu_numero="CP1",
        beneficiario_nome="Zumbrelix",
        beneficiario_cnpj=conta.fornecedor.cnpj,
    )
    monkeypatch.setattr(boletos, "ler_pdf", lambda _: Leitura("texto", campos))


def test_mesmo_boleto_ao_mesmo_tempo(leitura_pronta, juntos):
    juntos(boletos, "ler_pdf")

    def registrar():
        return boletos.registrar_boleto("1.pdf", b"pdf")[1]

    with em_paralelo(registrar, registrar) as novos:
        pass
    assert sorted(novos, key=str) == [False, True]
    assert Boleto.objects.count() == 1


def test_dois_boletos_da_mesma_conta_ao_mesmo_tempo(leitura_pronta, juntos):
    juntos(boletos, "comparar_com_a_conta")
    with em_paralelo(
        lambda: boletos.registrar_boleto("1.pdf", b"pdf")[0].situacao,
        lambda: boletos.registrar_boleto("2.pdf", b"outro pdf")[0].situacao,
    ) as situacoes:
        pass
    assert sorted(situacoes, key=str) == ["lido", "revisao"]
    assert "já tem boleto lido" in Boleto.objects.get(situacao="revisao").motivos[0]
