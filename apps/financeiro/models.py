from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models

# Só o formato: os CNPJs do projeto têm dígito verificador incorreto de propósito.
validar_cnpj = RegexValidator(
    r"\A[0-9A-Z]{12}[0-9]{2}\Z", "deve ter 14 posições, sem pontuação e com 2 dígitos no fim"
)


class Fornecedor(models.Model):
    codigo = models.PositiveIntegerField("código", unique=True)
    nome = models.CharField(max_length=120)
    cnpj = models.CharField("CNPJ", max_length=14, unique=True, validators=[validar_cnpj])

    class Meta:
        verbose_name = "fornecedor"
        verbose_name_plural = "fornecedores"
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class CategoriaContabil(models.Model):
    codigo = models.CharField("código", max_length=10, unique=True)
    nome = models.CharField(max_length=80)

    class Meta:
        verbose_name = "categoria contábil"
        verbose_name_plural = "plano de contas"
        ordering = ["codigo"]

    def __str__(self):
        return f"{self.codigo} {self.nome}"


class ContaAPagar(models.Model):
    codigo = models.PositiveIntegerField("código", unique=True)
    fornecedor = models.ForeignKey(Fornecedor, on_delete=models.PROTECT, related_name="contas")
    descricao = models.CharField("descrição", max_length=200)
    valor = models.DecimalField(max_digits=12, decimal_places=2)
    vencimento = models.DateField()
    # O CNAB reserva 20 posições para o "seu número".
    seu_numero = models.CharField("seu número", max_length=20, unique=True)

    class Meta:
        verbose_name = "conta a pagar"
        verbose_name_plural = "contas a pagar"
        ordering = ["vencimento", "codigo"]
        constraints = [
            models.CheckConstraint(condition=models.Q(valor__gt=0), name="conta_valor_positivo"),
        ]

    def __str__(self):
        return f"{self.seu_numero} - {self.fornecedor}"


class Importacao(models.Model):
    """Rastro de cada arquivo aceito. Arquivo recusado não altera nada no banco."""

    class Tipo(models.TextChoices):
        PLANO_DE_CONTAS = "plano_de_contas", "Plano de contas"
        FORNECEDORES = "fornecedores", "Fornecedores"
        CONTAS = "contas_a_pagar", "Contas a pagar"

    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    nome_arquivo = models.CharField("arquivo", max_length=255)
    hash_sha256 = models.CharField("hash SHA-256", max_length=64)
    importado_em = models.DateTimeField(auto_now_add=True)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="usuário",
        help_text="Vazio quando a importação foi feita pela linha de comando sem usuário.",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )
    linhas_lidas = models.PositiveIntegerField()
    linhas_novas = models.PositiveIntegerField()

    class Meta:
        verbose_name = "importação"
        verbose_name_plural = "importações"
        ordering = ["-importado_em"]
        constraints = [
            models.UniqueConstraint(
                fields=["tipo", "hash_sha256"], name="importacao_arquivo_unico"
            ),
        ]

    def __str__(self):
        return f"{self.nome_arquivo} em {self.importado_em:%d/%m/%Y %H:%M}"
