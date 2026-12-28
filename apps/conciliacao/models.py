from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.cnab.models import PagamentoRetorno
from apps.financeiro.models import ContaAPagar


class Conciliacao(models.Model):
    """Uma decisão das regras. Quando a situação muda, a decisão antiga fica no histórico."""

    class Situacao(models.TextChoices):
        CONCILIADO = "conciliado", "Conciliado"
        REJEITADO = "rejeitado", "Rejeitado"
        SEM_CORRESPONDENCIA = "sem_correspondencia", "Sem correspondência"
        DUPLICIDADE = "suspeita_de_duplicidade", "Suspeita de duplicidade"
        DIVERGENCIA_BOLETO = "divergencia_de_boleto", "Divergência de boleto"
        DIVERGENCIA_VALOR = "divergencia_de_valor", "Divergência de valor"
        EM_REVISAO = "em_revisao", "Em revisão"
        EM_ABERTO = "em_aberto", "Em aberto"

    situacao = models.CharField("situação", max_length=30, choices=Situacao.choices)
    # Conta em aberto não tem pagamento; pagamento sem correspondência não tem conta.
    conta = models.ForeignKey(
        ContaAPagar,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="conciliacoes",
    )
    pagamento = models.ForeignKey(
        PagamentoRetorno,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="conciliacoes",
    )
    regra = models.CharField(max_length=80)
    criterio = models.CharField("como a conta foi encontrada", max_length=40, blank=True)
    motivos = models.JSONField(default=list, blank=True)
    diferenca = models.DecimalField(
        "diferença",
        help_text="Valor pago menos o valor da conta.",
        max_digits=15,
        decimal_places=2,
        null=True,
        blank=True,
    )
    criada_em = models.DateTimeField(auto_now_add=True)
    atual = models.BooleanField(default=True)
    substituida_em = models.DateTimeField("substituída em", null=True, blank=True)

    class Meta:
        verbose_name = "conciliação"
        verbose_name_plural = "conciliações"
        ordering = ["-atual", "-criada_em", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["pagamento"], condition=Q(atual=True), name="decisao_atual_por_pagamento"
            ),
            models.UniqueConstraint(
                fields=["conta"],
                condition=Q(atual=True, pagamento__isnull=True),
                name="decisao_atual_por_conta_em_aberto",
            ),
            models.CheckConstraint(
                condition=~Q(situacao="conciliado")
                | Q(conta__isnull=False, pagamento__isnull=False),
                name="conciliado_tem_conta_e_pagamento",
            ),
            models.CheckConstraint(
                condition=Q(conta__isnull=False) | Q(pagamento__isnull=False),
                name="decisao_tem_conta_ou_pagamento",
            ),
        ]

    def __str__(self):
        return f"{self.get_situacao_display()}: {self.pagamento or self.conta}"


class RevisaoConciliacao(models.Model):
    """Conclusão de uma pessoa sobre uma decisão das regras. Não muda a situação."""

    class Conclusao(models.TextChoices):
        SEM_PROBLEMA = "sem_problema", "Conferido, sem problema"
        PROBLEMA = "problema", "Problema confirmado"
        AGUARDANDO = "aguardando", "Aguardando informação"

    conciliacao = models.ForeignKey(
        Conciliacao, verbose_name="decisão", on_delete=models.PROTECT, related_name="revisoes"
    )
    conclusao = models.CharField("conclusão", max_length=20, choices=Conclusao.choices)
    observacao = models.CharField("observação", max_length=300)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="usuário", on_delete=models.PROTECT
    )
    criada_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "revisão da conciliação"
        verbose_name_plural = "revisões da conciliação"
        ordering = ["-criada_em", "-id"]

    def __str__(self):
        return f"{self.get_conclusao_display()} por {self.usuario}"
