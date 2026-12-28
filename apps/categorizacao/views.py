from django import forms
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import OuterRef, Q, Subquery
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_safe

from apps.categorizacao.models import Categorizacao
from apps.categorizacao.servico import DecisaoDesatualizada, registrar_decisao_humana
from apps.financeiro.models import CategoriaContabil, ContaAPagar

FILAS = {"revisar": "Para revisar", "sistema": "Decididas pelo sistema", "pessoas": "Por pessoas"}


class DecisaoForm(forms.Form):
    categoria = forms.ModelChoiceField(CategoriaContabil.objects.all(), empty_label="Escolha")
    observacao = forms.CharField(label="Observação", max_length=300, required=False)
    anterior = forms.IntegerField(required=False, widget=forms.HiddenInput)


def contas_da_fila(fila: str):
    """Conta sem nenhuma sugestão também entra em "revisar": a API parada não a esconde."""
    atual = Categorizacao.objects.filter(conta=OuterRef("pk"), atual=True)
    contas = ContaAPagar.objects.annotate(
        situacao=Subquery(atual.values("situacao")), origem=Subquery(atual.values("origem"))
    )
    if fila == "revisar":
        return contas.filter(Q(situacao=None) | Q(situacao=Categorizacao.Situacao.REVISAO))
    aprovadas = contas.filter(situacao=Categorizacao.Situacao.APROVADA)
    if fila == "sistema":
        return aprovadas.exclude(origem=Categorizacao.Origem.PESSOA)
    return aprovadas.filter(origem=Categorizacao.Origem.PESSOA)


@require_safe
def lista(request):
    fila = request.GET.get("fila")
    if fila not in FILAS:
        fila = "revisar"
    contas = contas_da_fila(fila).select_related("fornecedor")
    pagina = Paginator(contas, 50).get_page(request.GET.get("pagina"))
    decisoes = Categorizacao.objects.filter(conta__in=list(pagina), atual=True)
    por_conta = {d.conta_id: d for d in decisoes.select_related("categoria", "usuario")}
    linhas = [(conta, por_conta.get(conta.pk)) for conta in pagina]
    contexto = {"filas": FILAS, "fila": fila, "pagina": pagina, "linhas": linhas}
    return render(request, "categorizacao/lista.html", contexto)


@require_http_methods(["GET", "HEAD", "POST"])
def detalhe(request, codigo):
    conta = get_object_or_404(ContaAPagar.objects.select_related("fornecedor"), codigo=codigo)
    historico = list(conta.categorizacoes.select_related("categoria", "usuario"))
    atual = next((decisao for decisao in historico if decisao.atual), None)

    if request.method == "POST":
        formulario = DecisaoForm(request.POST)
        if formulario.is_valid():
            dados = formulario.cleaned_data
            try:
                registrar_decisao_humana(
                    conta,
                    dados["categoria"],
                    request.user,
                    dados["observacao"],
                    dados["anterior"],
                )
            except DecisaoDesatualizada:
                messages.error(
                    request, "Esta conta recebeu outra decisão. Confira antes de mudar de novo."
                )
                return redirect("categoria", codigo=codigo)
            messages.success(request, f"Categoria de {conta.seu_numero} registrada.")
            return redirect("categorias")
    else:
        formulario = DecisaoForm(
            initial={
                "categoria": atual.categoria if atual else None,
                "anterior": atual.pk if atual else None,
            }
        )
    contexto = {
        "conta": conta,
        "atual": atual,
        "historico": historico,
        "formulario": formulario,
    }
    return render(request, "categorizacao/detalhe.html", contexto)
