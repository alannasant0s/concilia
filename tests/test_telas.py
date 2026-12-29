from hashlib import sha256

import pytest
from django.urls import reverse

from apps.boletos.codigos import codigo_para_linha, formatar_linha
from apps.boletos.models import Boleto, CorrecaoBoleto
from apps.categorizacao.categorizadores import Resposta, Simulado
from apps.categorizacao.models import Categorizacao
from apps.categorizacao.servico import categorizar
from apps.conciliacao.models import Conciliacao, RevisaoConciliacao
from apps.conciliacao.servico import conciliar
from apps.financeiro.models import CategoriaContabil
from tests.test_conciliacao import codigo, criar_conta, importar, pagamento

pytestmark = pytest.mark.django_db
PDF = b"%PDF-1.4 conteudo de teste"


@pytest.fixture
def pessoa(client, django_user_model):
    usuario = django_user_model.objects.create_user("ana", password="senha-de-teste")
    client.force_login(usuario)
    return usuario


@pytest.fixture
def conta():
    CategoriaContabil.objects.create(codigo="3.02", nome="Energia elétrica")
    CategoriaContabil.objects.create(codigo="3.03", nome="Água e esgoto")
    return criar_conta(1, situacao="revisao")


@pytest.fixture
def boleto(conta, settings, tmp_path):
    settings.PASTA_BOLETOS = tmp_path
    (tmp_path / "1.pdf").write_bytes(PDF)
    registro = conta.boletos.get()
    registro.hash_sha256 = sha256(PDF).hexdigest()
    registro.motivos = ["beneficiário diferente do fornecedor da conta"]
    registro.beneficiario_cnpj = "44555666000900"
    registro.save()
    return registro


def dados_do_boleto(**mudancas):
    dados = {
        "linha_digitavel": formatar_linha(codigo_para_linha(codigo(1))),
        "valor": "100,00",
        "vencimento": "10/03/2026",
        "seu_numero": "CP1",
        "beneficiario_nome": "Zumbrelix",
        "beneficiario_cnpj": "44.555.666/0001-00",
        "observacao": "CNPJ conferido no PDF",
    }
    return dados | mudancas


# Acesso


def test_telas_exigem_login(client, boleto):
    conciliar()
    decisao = Conciliacao.objects.get()
    enderecos = [
        reverse("inicio"),
        reverse("categorias"),
        reverse("categoria", args=[boleto.conta.codigo]),
        reverse("boletos"),
        reverse("boleto", args=[boleto.pk]),
        reverse("boleto_pdf", args=[boleto.pk]),
        reverse("conciliacoes"),
        reverse("conciliacao", args=[decisao.pk]),
    ]
    for endereco in enderecos:
        for resposta in (client.get(endereco), client.post(endereco)):
            assert resposta.status_code == 302, endereco
            assert resposta.url.startswith(reverse("entrar")), endereco


def test_login_abre_e_leva_ao_inicio(client, django_user_model):
    django_user_model.objects.create_user("ana", password="senha-de-teste")
    assert client.get(reverse("entrar")).status_code == 200

    resposta = client.post(reverse("entrar"), {"username": "ana", "password": "senha-de-teste"})

    assert resposta.url == reverse("inicio")


def test_inicio_mostra_as_pendencias(client, pessoa, boleto):
    conciliar()
    pagina = client.get(reverse("inicio"))

    assert pagina.context["pendencias"] == {"categorias": 1, "boletos": 1, "conciliacoes": 1}


def test_painel_bate_com_o_banco(client, pessoa):
    for numero in range(1, 5):
        criar_conta(numero)
    importar(pagamento(1), pagamento(2, rejeitado=True), pagamento(9))
    conciliar()

    painel = client.get(reverse("inicio")).context["painel"]

    assert [(g["nome"], g["total"]) for g in painel["grupos"]] == [
        ("Conciliados", 1),
        ("Pendentes", 2),
        ("Divergências", 2),
    ]
    assert painel["total"] == Conciliacao.objects.filter(atual=True).count() == 5
    linhas = {linha["situacao"]: linha["total"] for g in painel["grupos"] for linha in g["linhas"]}
    assert linhas["em_aberto"] == 2
    assert linhas["rejeitado"] == linhas["sem_correspondencia"] == 1


def test_painel_mostra_todas_as_situacoes_mesmo_sem_casos(client, pessoa):
    painel = client.get(reverse("inicio")).context["painel"]

    linhas = [linha["situacao"] for grupo in painel["grupos"] for linha in grupo["linhas"]]
    assert sorted(linhas) == sorted(Conciliacao.Situacao.values)


# Categorias


def sugerir(confianca):
    texto = f'{{"categoria": "3.02", "confianca": {confianca}, "justificativa": "<b>luz</b>"}}'
    categorizar(Simulado(lambda pedido: Resposta(texto)))
    return Categorizacao.objects.get(atual=True)


def test_conta_sem_sugestao_tambem_pode_ser_decidida(client, pessoa, conta):
    assert conta.seu_numero in client.get(reverse("categorias")).content.decode()

    luz = CategoriaContabil.objects.get(codigo="3.02")
    dados = {"categoria": luz.pk, "anterior": "", "observacao": ""}
    client.post(reverse("categoria", args=[conta.codigo]), dados)

    assert Categorizacao.objects.get(atual=True).usuario == pessoa


def test_pessoa_corrige_a_sugestao(client, pessoa, conta):
    sugestao = sugerir(0.4)
    agua = CategoriaContabil.objects.get(codigo="3.03")
    endereco = reverse("categoria", args=[conta.codigo])

    pagina = client.get(endereco).content.decode()
    assert "&lt;b&gt;luz&lt;/b&gt;" in pagina  # texto do modelo nunca vira HTML
    client.post(endereco, {"categoria": agua.pk, "anterior": sugestao.pk, "observacao": "água"})

    decisao = Categorizacao.objects.get(atual=True)
    assert (decisao.categoria, decisao.usuario) == (agua, pessoa)
    pagina = client.get(endereco).content.decode()
    assert "ana" in pagina and "simulado" in pagina  # histórico com quem e o quê


def test_decisao_automatica_aparece_na_sua_fila(client, pessoa, conta):
    sugerir(0.95)

    assert conta.seu_numero not in client.get(reverse("categorias")).content.decode()
    pagina = client.get(reverse("categorias"), {"fila": "sistema"}).content.decode()
    assert conta.seu_numero in pagina and "simulado" in pagina


def test_formulario_antigo_e_recusado_com_aviso(client, pessoa, conta):
    sugestao = sugerir(0.4)
    luz = CategoriaContabil.objects.get(codigo="3.02")
    dados = {"categoria": luz.pk, "anterior": sugestao.pk, "observacao": ""}
    endereco = reverse("categoria", args=[conta.codigo])

    client.post(endereco, dados)
    resposta = client.post(endereco, dados, follow=True)

    assert "outra decisão" in resposta.content.decode()
    assert Categorizacao.objects.count() == 2


# Boletos


def test_corrigir_o_boleto_libera_a_conciliacao(client, pessoa, boleto):
    importar(pagamento(1))
    conciliar()
    assert Conciliacao.objects.get(atual=True).situacao == "em_revisao"

    client.post(reverse("boleto", args=[boleto.pk]), dados_do_boleto())

    boleto.refresh_from_db()
    assert boleto.situacao == Boleto.Situacao.LIDO
    assert boleto.beneficiario_cnpj == "44555666000100"
    correcao = CorrecaoBoleto.objects.get()
    assert correcao.usuario == pessoa
    assert correcao.antes["beneficiario_cnpj"] == "44555666000900"
    assert correcao.motivos == ["beneficiário diferente do fornecedor da conta"]
    assert Conciliacao.objects.get(atual=True).situacao == "conciliado"


@pytest.mark.parametrize(
    ("mudancas", "motivo"),
    [
        ({"beneficiario_cnpj": "44.555.666/0009-00"}, "beneficiário diferente"),
        ({"valor": "100,01"}, "diferente da linha digitável"),
        ({"linha_digitavel": "1" * 47}, "não confere"),
        ({"seu_numero": "CP999"}, "nenhuma conta"),
        ({"vencimento": ""}, "obrigatório"),
    ],
)
def test_correcao_passa_pelas_mesmas_conferencias(client, pessoa, boleto, mudancas, motivo):
    pagina = client.post(reverse("boleto", args=[boleto.pk]), dados_do_boleto(**mudancas))

    assert motivo in pagina.content.decode()
    boleto.refresh_from_db()
    assert boleto.situacao == Boleto.Situacao.REVISAO
    assert not CorrecaoBoleto.objects.exists()


def test_correcao_e_desfeita_se_a_conciliacao_falhar(client, pessoa, boleto, monkeypatch):
    def falhar():
        raise RuntimeError("falha de teste")

    monkeypatch.setattr("apps.conciliacao.servico.conciliar", falhar)
    with pytest.raises(RuntimeError):
        client.post(reverse("boleto", args=[boleto.pk]), dados_do_boleto())

    boleto.refresh_from_db()
    assert boleto.situacao == Boleto.Situacao.REVISAO
    assert not CorrecaoBoleto.objects.exists()


def test_boleto_ja_lido_nao_e_corrigido_de_novo(client, pessoa, boleto):
    endereco = reverse("boleto", args=[boleto.pk])
    client.post(endereco, dados_do_boleto())
    client.post(endereco, dados_do_boleto())

    assert CorrecaoBoleto.objects.count() == 1


def test_pdf_abre_so_se_for_o_mesmo_que_foi_lido(client, pessoa, boleto, tmp_path):
    endereco = reverse("boleto_pdf", args=[boleto.pk])
    resposta = client.get(endereco)
    assert resposta.content == PDF
    assert resposta["Content-Type"] == "application/pdf"

    (tmp_path / "1.pdf").write_bytes(b"outro")
    assert client.get(endereco).status_code == 404
    boleto.arquivo = "../segredo.pdf"
    boleto.save()
    assert client.get(endereco).status_code == 404


# Conciliação


def test_conclusao_e_registrada_sem_mudar_a_regra(client, pessoa):
    criar_conta(1)
    conciliar()
    decisao = Conciliacao.objects.get()
    endereco = reverse("conciliacao", args=[decisao.pk])

    dados = {"conclusao": "sem_problema", "observacao": "vence no mês que vem"}
    client.post(endereco, dados)

    revisao = RevisaoConciliacao.objects.get()
    assert (revisao.usuario, revisao.conciliacao) == (pessoa, decisao)
    decisao.refresh_from_db()
    assert decisao.situacao == "em_aberto"
    assert client.get(reverse("inicio")).context["pendencias"]["conciliacoes"] == 0
    pagina = client.get(endereco).content.decode()
    assert "Em aberto" in pagina and "vence no mês que vem" in pagina and "ana" in pagina


def test_aguardando_continua_pendente(client, pessoa):
    criar_conta(1)
    conciliar()
    endereco = reverse("conciliacao", args=[Conciliacao.objects.get().pk])

    client.post(endereco, {"conclusao": "aguardando", "observacao": "perguntei ao banco"})

    assert client.get(reverse("inicio")).context["pendencias"]["conciliacoes"] == 1


def test_conclusao_exige_observacao(client, pessoa):
    criar_conta(1)
    conciliar()
    endereco = reverse("conciliacao", args=[Conciliacao.objects.get().pk])

    client.post(endereco, {"conclusao": "sem_problema", "observacao": " "})

    assert not RevisaoConciliacao.objects.exists()


def test_decisao_substituida_ou_conciliada_nao_recebe_conclusao(client, pessoa):
    criar_conta(1)
    conciliar()
    antiga = Conciliacao.objects.get()
    importar(pagamento(1))
    conciliar()
    dados = {"conclusao": "sem_problema", "observacao": "ok"}

    for decisao in (antiga, Conciliacao.objects.get(atual=True)):
        client.post(reverse("conciliacao", args=[decisao.pk]), dados)

    assert not RevisaoConciliacao.objects.exists()


def test_situacao_nova_volta_para_a_fila(client, pessoa):
    criar_conta(1)
    conciliar()
    endereco = reverse("conciliacao", args=[Conciliacao.objects.get().pk])
    client.post(endereco, {"conclusao": "sem_problema", "observacao": "ok"})

    importar(pagamento(1, rejeitado=True))
    conciliar()

    assert client.get(reverse("inicio")).context["pendencias"]["conciliacoes"] == 1
