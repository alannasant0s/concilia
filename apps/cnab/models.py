from django.conf import settings
from django.db import models


class ArquivoRetorno(models.Model):
    """Retorno aceito. Arquivo recusado não altera nada no banco."""

    nome_arquivo = models.CharField("arquivo", max_length=255)
    hash_sha256 = models.CharField("hash SHA-256", max_length=64, unique=True)
    banco = models.CharField(max_length=3)
    sequencia = models.CharField("sequência", max_length=6)
    data_geracao = models.DateField("data de geração", null=True, blank=True)
    quantidade = models.PositiveIntegerField("pagamentos")
    valor_total = models.DecimalField(max_digits=18, decimal_places=2)
    avisos = models.JSONField(default=list, blank=True)
    importado_em = models.DateTimeField(auto_now_add=True)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="usuário",
        help_text="Vazio quando a importação foi feita pela linha de comando sem usuário.",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )

    class Meta:
        verbose_name = "arquivo de retorno"
        verbose_name_plural = "arquivos de retorno"
        ordering = ["-data_geracao", "nome_arquivo"]

    def __str__(self):
        return self.nome_arquivo


class PagamentoRetorno(models.Model):
    """Um pagamento como o banco informou, sem interpretação."""

    arquivo = models.ForeignKey(ArquivoRetorno, on_delete=models.PROTECT, related_name="pagamentos")
    linha = models.PositiveIntegerField(help_text="Linha do segmento J no arquivo.")
    seu_numero = models.CharField("seu número", max_length=20, blank=True, db_index=True)
    codigo_barras = models.CharField("código de barras", max_length=44, db_index=True)
    beneficiario_nome = models.CharField("beneficiário", max_length=40, blank=True)
    beneficiario_cnpj = models.CharField("CNPJ do beneficiário", max_length=14, blank=True)
    valor_titulo = models.DecimalField("valor do título", max_digits=15, decimal_places=2)
    desconto = models.DecimalField(max_digits=15, decimal_places=2)
    acrescimo = models.DecimalField("acréscimo", max_digits=15, decimal_places=2)
    valor_pago = models.DecimalField(max_digits=15, decimal_places=2)
    vencimento = models.DateField(null=True, blank=True)
    data_pagamento = models.DateField("data do pagamento", null=True, blank=True)
    ocorrencias = models.JSONField("ocorrências", default=list)
    autenticacao = models.CharField("autenticação", max_length=64, blank=True)

    class Meta:
        verbose_name = "pagamento"
        verbose_name_plural = "pagamentos"
        ordering = ["arquivo", "linha"]
        constraints = [
            models.UniqueConstraint(fields=["arquivo", "linha"], name="pagamento_linha_unica"),
        ]

    def __str__(self):
        return f"{self.seu_numero or 'sem número'} ({self.arquivo}, linha {self.linha})"
