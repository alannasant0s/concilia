from django.contrib import admin

from apps.boletos.models import Boleto
from config.admin import SomenteLeituraAdmin


@admin.register(Boleto)
class BoletoAdmin(SomenteLeituraAdmin):
    list_display = ["arquivo", "situacao", "metodo", "conta", "valor", "vencimento", "motivo"]
    list_filter = ["situacao", "metodo"]
    list_select_related = ["conta__fornecedor"]
    search_fields = ["arquivo", "seu_numero", "beneficiario_nome", "codigo_barras"]

    @admin.display(description="motivos da revisão")
    def motivo(self, boleto):
        return "; ".join(boleto.motivos)
