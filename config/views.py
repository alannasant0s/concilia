from django.contrib.auth.decorators import login_not_required
from django.db import Error, connection
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_safe

from apps.boletos.models import Boleto
from apps.categorizacao.views import contas_da_fila
from apps.conciliacao.painel import montar_painel
from apps.conciliacao.revisao import pendentes


@login_not_required
def saude(request):
    """Informa se a aplicação está no ar e consegue consultar o banco."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Error:
        return JsonResponse({"situacao": "erro", "banco": "indisponível"}, status=503)
    return JsonResponse({"situacao": "ok", "banco": "ok"})


@require_safe
def inicio(request):
    pendencias = {
        "categorias": contas_da_fila("revisar").count(),
        "boletos": Boleto.objects.filter(situacao=Boleto.Situacao.REVISAO).count(),
        "conciliacoes": pendentes().count(),
    }
    contexto = {"painel": montar_painel(), "pendencias": pendencias}
    return render(request, "inicio.html", contexto)
