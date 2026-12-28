from django.contrib import admin

from apps.financeiro.models import CategoriaContabil, ContaAPagar, Fornecedor, Importacao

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


@admin.register(Importacao)
class ImportacaoAdmin(admin.ModelAdmin):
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

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
