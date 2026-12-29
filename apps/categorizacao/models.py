from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.financeiro.models import CategoriaContabil, ContaAPagar


class Categorizacao(models.Model):
    """Uma sugestão do sistema ou a decisão de uma pessoa. A antiga fica no histórico."""

    class Origem(models.TextChoices):
        PALAVRAS_CHAVE = "palavras_chave", "Palavras-chave"
        MODELO = "modelo", "Modelo de linguagem"
        SIMULADO = "simulado", "Simulado"
        PESSOA = "pessoa", "Pessoa"

    class Situacao(models.TextChoices):
        APROVADA = "aprovada", "Aprovada"
        REVISAO = "revisao", "Em revisão"

    conta = models.ForeignKey(ContaAPagar, on_delete=models.PROTECT, related_name="categorizacoes")
    situacao = models.CharField("situação", max_length=10, choices=Situacao.choices)
    categoria = models.ForeignKey(
        CategoriaContabil, on_delete=models.PROTECT, null=True, blank=True
    )
    origem = models.CharField(max_length=20, choices=Origem.choices)
    criada_em = models.DateTimeField(auto_now_add=True)
    atual = models.BooleanField(default=True)
    substituida_em = models.DateTimeField("substituída em", null=True, blank=True)

    # Preenchidos quando o sistema sugere.
    modelo = models.CharField(max_length=80, blank=True)
    versao = models.CharField("versão das regras ou do prompt", max_length=20, blank=True)
    confianca = models.DecimalField(
        "confiança", max_digits=4, decimal_places=3, null=True, blank=True
    )
    limite = models.DecimalField(
        "limite usado", max_digits=4, decimal_places=3, null=True, blank=True
    )
    justificativa = models.TextField(blank=True)
    motivos = models.JSONField("motivos da revisão", default=list, blank=True)
    falha = models.BooleanField(
        "falha do serviço", default=False, help_text="Sem resposta, a conta é tentada de novo."
    )
    tokens_entrada = models.PositiveIntegerField("tokens de entrada", default=0)
    tokens_saida = models.PositiveIntegerField("tokens de saída", default=0)
    duracao_ms = models.PositiveIntegerField(
        "tempo da chamada (ms)", null=True, blank=True, help_text="Vazio quando não foi medido."
    )

    # Preenchidos quando uma pessoa decide.
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="usuário",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )
    observacao = models.CharField("observação", max_length=300, blank=True)

    class Meta:
        verbose_name = "categorização"
        verbose_name_plural = "categorizações"
        ordering = ["-atual", "-criada_em", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["conta"], condition=Q(atual=True), name="categorizacao_atual_por_conta"
            ),
            models.CheckConstraint(
                condition=~Q(situacao="aprovada") | Q(categoria__isnull=False),
                name="categorizacao_aprovada_tem_categoria",
            ),
            models.CheckConstraint(
                condition=Q(origem="pessoa", usuario__isnull=False)
                | (~Q(origem="pessoa") & Q(usuario__isnull=True)),
                name="categorizacao_de_pessoa_diz_quem",
            ),
        ]

    def __str__(self):
        return f"{self.conta.seu_numero}: {self.categoria or 'sem categoria'}"

    @property
    def autor(self):
        """Quem ou o que tomou a decisão."""
        if self.origem == self.Origem.PESSOA:
            return self.usuario.get_username()
        if self.origem == self.Origem.MODELO:
            return f"{self.modelo} (prompt {self.versao})"
        return f"{self.modelo} (versão {self.versao})"
