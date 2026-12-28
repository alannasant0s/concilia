from django import forms
from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_safe

from apps.conciliacao.models import Conciliacao, RevisaoConciliacao
from apps.conciliacao.revisao import (
    NaoPodeSerRevisada,
    com_ultima_conclusao,
    pendentes,
    registrar_conclusao,
)


class ConclusaoForm(forms.ModelForm):
    class Meta:
        model = RevisaoConciliacao
        fields = ["conclusao", "observacao"]


@require_safe
def lista(request):
    situacoes = dict(Conciliacao.Situacao.choices)
    situacao = request.GET.get("situacao", "")
    revisadas = request.GET.get("fila") == "revisadas"
    if revisadas:
        decisoes = com_ultima_conclusao().exclude(ultima_conclusao=None)
    else:
        decisoes = pendentes()
    if situacao in situacoes:
        decisoes = decisoes.filter(situacao=situacao)
    decisoes = decisoes.select_related("conta__fornecedor", "pagamento").order_by("situacao", "id")
    situacoes.pop(Conciliacao.Situacao.CONCILIADO)
    contexto = {
        "pagina": Paginator(decisoes, 50).get_page(request.GET.get("pagina")),
        "situacoes": situacoes,
        "situacao": situacao,
        "revisadas": revisadas,
    }
    return render(request, "conciliacao/lista.html", contexto)


@require_http_methods(["GET", "HEAD", "POST"])
def detalhe(request, pk):
    decisoes = Conciliacao.objects.select_related("conta__fornecedor", "pagamento__arquivo")
    decisao = get_object_or_404(decisoes, pk=pk)
    formulario = ConclusaoForm(request.POST or None)
    if request.method == "POST" and formulario.is_valid():
        try:
            registrar_conclusao(decisao.pk, **formulario.cleaned_data, usuario=request.user)
        except NaoPodeSerRevisada:
            messages.error(request, "Esta decisão mudou e não precisa mais de conclusão.")
        else:
            messages.success(request, "Conclusão registrada.")
        return redirect("conciliacoes")
    contexto = {
        "decisao": decisao,
        "revisoes": decisao.revisoes.select_related("usuario"),
        "pode_revisar": decisao.atual and decisao.situacao != Conciliacao.Situacao.CONCILIADO,
        "formulario": formulario,
    }
    return render(request, "conciliacao/detalhe.html", contexto)
