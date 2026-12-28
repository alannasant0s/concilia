from django.contrib import admin

from apps.cnab.models import ArquivoRetorno, PagamentoRetorno
from config.admin import SomenteLeituraAdmin


@admin.register(ArquivoRetorno)
class ArquivoRetornoAdmin(SomenteLeituraAdmin):
    list_display = ["nome_arquivo", "data_geracao", "quantidade", "valor_total", "importado_em"]
    search_fields = ["nome_arquivo", "hash_sha256"]


@admin.register(PagamentoRetorno)
class PagamentoRetornoAdmin(SomenteLeituraAdmin):
    list_display = ["seu_numero", "beneficiario_nome", "valor_pago", "data_pagamento", "arquivo"]
    list_filter = ["arquivo"]
    list_select_related = ["arquivo"]
    search_fields = ["seu_numero", "codigo_barras", "beneficiario_nome"]
