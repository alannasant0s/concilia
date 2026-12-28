from django.contrib import admin

from apps.conciliacao.models import Conciliacao
from config.admin import SomenteLeituraAdmin


@admin.register(Conciliacao)
class ConciliacaoAdmin(SomenteLeituraAdmin):
    list_display = ["identificacao", "situacao", "diferenca", "motivo", "criada_em", "atual"]
    list_filter = ["atual", "situacao"]
    list_select_related = ["conta__fornecedor", "pagamento__arquivo"]
    search_fields = [
        "conta__seu_numero",
        "pagamento__seu_numero",
        "conta__fornecedor__nome",
    ]

    @admin.display(description="seu número")
    def identificacao(self, decisao):
        return (decisao.pagamento or decisao.conta).seu_numero

    @admin.display(description="motivos")
    def motivo(self, decisao):
        return "; ".join(decisao.motivos)
