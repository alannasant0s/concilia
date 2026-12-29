"""Correção humana de um boleto em revisão, com as mesmas conferências da leitura."""

from dataclasses import asdict

from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction

from apps.boletos.leitura import Campos, conferir
from apps.boletos.models import Boleto, CorrecaoBoleto
from apps.boletos.servico import codigo_da_linha, comparar_com_a_conta
from apps.boletos.sinais import boleto_corrigido


class CorrecaoRecusada(Exception):
    def __init__(self, motivos: list[str]):
        super().__init__("; ".join(motivos))
        self.motivos = motivos


def _em_json(campos: Campos) -> dict:
    codificador = DjangoJSONEncoder()
    return {
        nome: valor if isinstance(valor, str | None) else codificador.default(valor)
        for nome, valor in asdict(campos).items()
    }


@transaction.atomic
def corrigir_boleto(boleto_id: int, campos: Campos, usuario, observacao: str = "") -> Boleto:
    boleto = Boleto.objects.select_for_update().get(pk=boleto_id)
    if boleto.situacao != Boleto.Situacao.REVISAO:
        raise CorrecaoRecusada(["o boleto não está mais em revisão"])

    conta, divergencias = comparar_com_a_conta(campos)
    motivos = conferir(campos) + divergencias
    if motivos:
        raise CorrecaoRecusada(motivos)

    antes = Campos(**{nome: getattr(boleto, nome) for nome in asdict(campos)})
    CorrecaoBoleto.objects.create(
        boleto=boleto,
        usuario=usuario,
        motivos=boleto.motivos,
        antes=_em_json(antes),
        depois=_em_json(campos),
        observacao=observacao,
    )
    for nome, valor in asdict(campos).items():
        setattr(boleto, nome, valor)
    boleto.codigo_barras = codigo_da_linha(campos.linha_digitavel)
    boleto.conta = conta
    boleto.situacao = Boleto.Situacao.LIDO
    boleto.motivos = []
    boleto.save()
    boleto_corrigido.send(sender=Boleto, boleto=boleto)
    return boleto
