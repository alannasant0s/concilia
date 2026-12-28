from dataclasses import asdict
from decimal import Decimal
from hashlib import sha256

from django.db import transaction

from apps.cnab.leitor import ler_retorno
from apps.cnab.models import ArquivoRetorno, PagamentoRetorno


def importar_retorno(nome: str, conteudo: bytes, usuario=None) -> tuple[ArquivoRetorno, bool]:
    """Devolve o arquivo e se ele é novo. Levanta RetornoInvalido se for recusado."""
    resumo = sha256(conteudo).hexdigest()
    existente = ArquivoRetorno.objects.filter(hash_sha256=resumo).first()
    if existente:
        return existente, False

    retorno = ler_retorno(conteudo)
    with transaction.atomic():
        arquivo = ArquivoRetorno.objects.create(
            nome_arquivo=nome,
            hash_sha256=resumo,
            banco=retorno.banco,
            sequencia=retorno.sequencia,
            data_geracao=retorno.data_geracao,
            quantidade=len(retorno.pagamentos),
            valor_total=sum((p.valor_pago for p in retorno.pagamentos), Decimal("0.00")),
            avisos=retorno.avisos,
            usuario=usuario,
        )
        PagamentoRetorno.objects.bulk_create(
            PagamentoRetorno(arquivo=arquivo, **(asdict(p) | {"ocorrencias": list(p.ocorrencias)}))
            for p in retorno.pagamentos
        )
    return arquivo, True
