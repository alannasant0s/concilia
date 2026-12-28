from django.contrib import admin

from apps.categorizacao.models import Categorizacao
from config.admin import SomenteLeituraAdmin


@admin.register(Categorizacao)
class CategorizacaoAdmin(SomenteLeituraAdmin):
    list_display = ["conta", "categoria", "situacao", "autor", "confianca", "criada_em", "atual"]
    list_filter = ["atual", "situacao", "origem", "categoria"]
    list_select_related = ["conta__fornecedor", "categoria", "usuario"]
    search_fields = ["conta__seu_numero", "conta__descricao", "conta__fornecedor__nome"]
