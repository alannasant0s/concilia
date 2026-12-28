from django.contrib import admin

from apps.financeiro.models import CategoriaContabil, ContaAPagar, Fornecedor, Importacao
from config.admin import SomenteLeituraAdmin

admin.site.site_header = "Concilia (dados fictícios)"
admin.site.site_title = "Concilia"
admin.site.index_title = "Cadastros"


@admin.register(Fornecedor)
class FornecedorAdmin(admin.ModelAdmin):
    list_display = ["codigo", "nome", "cnpj"]
    list_display_links = ["codigo", "nome"]
    search_fields = ["nome", "cnpj"]


@admin.register(CategoriaContabil)
class CategoriaContabilAdmin(admin.ModelAdmin):
    list_display = ["codigo", "nome"]
    search_fields = ["codigo", "nome"]


@admin.register(ContaAPagar)
class ContaAPagarAdmin(admin.ModelAdmin):
    list_display = ["seu_numero", "fornecedor", "descricao", "valor", "vencimento"]
    list_filter = ["vencimento", "fornecedor"]
    list_select_related = ["fornecedor"]
    search_fields = ["seu_numero", "descricao", "fornecedor__nome"]
    autocomplete_fields = ["fornecedor"]
    date_hierarchy = "vencimento"

    def has_delete_permission(self, request, obj=None):
        # Apagar quebraria o rastro, e reimportar o mesmo arquivo não traria a conta de volta.
        return False


@admin.register(Importacao)
class ImportacaoAdmin(SomenteLeituraAdmin):
    """Rastro das importações: só para consulta."""

    list_display = [
        "nome_arquivo",
        "tipo",
        "importado_em",
        "usuario",
        "linhas_lidas",
        "linhas_novas",
    ]
    list_filter = ["tipo"]
    list_select_related = ["usuario"]
    search_fields = ["nome_arquivo", "hash_sha256"]
