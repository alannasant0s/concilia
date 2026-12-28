from django.conf import settings
from django.db import models

from apps.financeiro.models import ContaAPagar


class Boleto(models.Model):
    """Resultado da leitura de um PDF, com o método usado e os motivos de revisão."""

    class Metodo(models.TextChoices):
        TEXTO = "texto", "Texto do PDF"
        OCR = "ocr", "OCR (Tesseract)"
        NENHUM = "nenhum", "Não foi possível ler"

    class Situacao(models.TextChoices):
        LIDO = "lido", "Lido"
        REVISAO = "revisao", "Em revisão"

    arquivo = models.CharField(max_length=255)
    hash_sha256 = models.CharField("hash SHA-256", max_length=64, unique=True)
    metodo = models.CharField("método", max_length=10, choices=Metodo.choices)
    tratamento = models.CharField("tratamento da imagem", max_length=30, blank=True)
    situacao = models.CharField("situação", max_length=10, choices=Situacao.choices)
    motivos = models.JSONField("motivos da revisão", default=list, blank=True)
    lido_em = models.DateTimeField(auto_now_add=True)

    # Campos como foram lidos. Em revisão, podem estar vazios ou errados.
    linha_digitavel = models.CharField("linha digitável", max_length=47, blank=True)
    codigo_barras = models.CharField("código de barras", max_length=44, blank=True, db_index=True)
    valor = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    vencimento = models.DateField(null=True, blank=True)
    seu_numero = models.CharField("seu número", max_length=20, blank=True)
    beneficiario_nome = models.CharField("beneficiário", max_length=200, blank=True)
    beneficiario_cnpj = models.CharField("CNPJ do beneficiário", max_length=14, blank=True)
    conta = models.ForeignKey(
        ContaAPagar, on_delete=models.PROTECT, null=True, blank=True, related_name="boletos"
    )

    class Meta:
        ordering = ["arquivo"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(situacao="revisao")
                | (models.Q(conta__isnull=False) & ~models.Q(codigo_barras="")),
                name="boleto_lido_tem_conta_e_codigo",
            ),
            models.UniqueConstraint(
                fields=["conta"],
                condition=models.Q(situacao="lido"),
                name="boleto_lido_unico_por_conta",
            ),
        ]

    def __str__(self):
        return self.arquivo


class CorrecaoBoleto(models.Model):
    """Rastro da correção: o que o sistema leu, por que duvidou e o que a pessoa informou."""

    boleto = models.OneToOneField(Boleto, on_delete=models.PROTECT, related_name="correcao")
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="usuário", on_delete=models.PROTECT
    )
    criada_em = models.DateTimeField(auto_now_add=True)
    motivos = models.JSONField("motivos da revisão")
    antes = models.JSONField("campos lidos pelo sistema")
    depois = models.JSONField("campos corrigidos")
    observacao = models.CharField("observação", max_length=300, blank=True)

    class Meta:
        verbose_name = "correção de boleto"
        verbose_name_plural = "correções de boletos"
        ordering = ["-criada_em"]

    def __str__(self):
        return f"{self.boleto} por {self.usuario}"
