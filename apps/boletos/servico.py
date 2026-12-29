"""Registra a leitura de um boleto e a compara com a conta a pagar."""

from hashlib import sha256

from django.db import IntegrityError, transaction

from apps.boletos.codigos import CodigoInvalido, linha_para_codigo
from apps.boletos.leitura import Campos, Leitura, ler_pdf
from apps.boletos.models import Boleto
from apps.financeiro.models import ContaAPagar


def comparar_com_a_conta(campos: Campos) -> tuple[ContaAPagar | None, list[str]]:
    if not campos.seu_numero:
        return None, []  # a leitura já registrou esse motivo
    conta = (
        ContaAPagar.objects.select_related("fornecedor")
        .filter(seu_numero=campos.seu_numero)
        .first()
    )
    if conta is None:
        return None, [f"nenhuma conta com o seu número {campos.seu_numero}"]

    problemas = []
    if campos.valor is not None and campos.valor != conta.valor:
        problemas.append(f"valor diferente da conta: {campos.valor} e {conta.valor}")
    if campos.vencimento is not None and campos.vencimento != conta.vencimento:
        problemas.append(
            f"vencimento diferente da conta: {campos.vencimento:%d/%m/%Y} e "
            f"{conta.vencimento:%d/%m/%Y}"
        )
    if campos.beneficiario_cnpj and campos.beneficiario_cnpj != conta.fornecedor.cnpj:
        problemas.append("beneficiário diferente do fornecedor da conta")
    if conta.boletos.filter(situacao=Boleto.Situacao.LIDO).exists():
        problemas.append("a conta já tem boleto lido")
    return conta, problemas


def codigo_da_linha(linha_digitavel: str) -> str:
    try:
        return linha_para_codigo(linha_digitavel)
    except CodigoInvalido:
        return ""


def registrar_boleto(arquivo: str, conteudo: bytes) -> tuple[Boleto, bool]:
    """Devolve o boleto e se ele é novo. O mesmo PDF nunca é registrado duas vezes."""
    resumo = sha256(conteudo).hexdigest()
    existente = Boleto.objects.filter(hash_sha256=resumo).first()
    if existente:
        return existente, False

    leitura = ler_pdf(conteudo)
    try:
        return _gravar(arquivo, resumo, leitura), True
    except IntegrityError:
        # Outra execução gravou enquanto esta lia: o mesmo PDF ou outro boleto da mesma conta.
        existente = Boleto.objects.filter(hash_sha256=resumo).first()
        if existente:
            return existente, False
        # A nova comparação encontra o boleto da outra execução e manda este para revisão.
        return _gravar(arquivo, resumo, leitura), True


def _gravar(arquivo: str, resumo: str, leitura: Leitura) -> Boleto:
    campos = leitura.campos
    with transaction.atomic():
        conta, divergencias = comparar_com_a_conta(campos)
        motivos = leitura.problemas + divergencias
        return Boleto.objects.create(
            arquivo=arquivo,
            hash_sha256=resumo,
            metodo=leitura.metodo,
            tratamento=leitura.tratamento,
            situacao=Boleto.Situacao.REVISAO if motivos else Boleto.Situacao.LIDO,
            motivos=motivos,
            linha_digitavel=campos.linha_digitavel,
            codigo_barras=codigo_da_linha(campos.linha_digitavel),
            valor=campos.valor,
            vencimento=campos.vencimento,
            seu_numero=campos.seu_numero,
            beneficiario_nome=campos.beneficiario_nome[:200],
            beneficiario_cnpj=campos.beneficiario_cnpj,
            conta=conta,
        )
