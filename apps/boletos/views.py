import re
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from django import forms
from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_safe

from apps.boletos.correcao import CorrecaoRecusada, corrigir_boleto
from apps.boletos.leitura import Campos
from apps.boletos.models import Boleto, CorrecaoBoleto
from apps.conciliacao.servico import conciliar


class CorrecaoForm(forms.Form):
    linha_digitavel = forms.CharField(label="Linha digitável", max_length=70)
    valor = forms.DecimalField(
        max_digits=12, decimal_places=2, localize=True, help_text="Sem ponto de milhar: 1234,56"
    )
    vencimento = forms.DateField(help_text="dia/mês/ano")
    seu_numero = forms.CharField(label="Número do documento", max_length=20)
    beneficiario_nome = forms.CharField(label="Beneficiário", max_length=200, required=False)
    beneficiario_cnpj = forms.CharField(label="CNPJ do beneficiário", max_length=20)
    observacao = forms.CharField(label="Observação", max_length=300, required=False)

    def clean_linha_digitavel(self):
        return re.sub(r"[ .]", "", self.cleaned_data["linha_digitavel"])

    def clean_beneficiario_cnpj(self):
        return re.sub(r"[ ./-]", "", self.cleaned_data["beneficiario_cnpj"])


@require_safe
def lista(request):
    contexto = {
        "boletos": Boleto.objects.filter(situacao=Boleto.Situacao.REVISAO),
        "correcoes": CorrecaoBoleto.objects.select_related("boleto", "usuario")[:50],
    }
    return render(request, "boletos/lista.html", contexto)


@require_http_methods(["GET", "HEAD", "POST"])
def detalhe(request, pk):
    boleto = get_object_or_404(Boleto.objects.select_related("conta__fornecedor"), pk=pk)
    em_revisao = boleto.situacao == Boleto.Situacao.REVISAO
    formulario = CorrecaoForm(
        request.POST or None,
        initial={nome: getattr(boleto, nome) for nome in asdict(Campos())},
    )
    if request.method == "POST" and formulario.is_valid():
        dados = dict(formulario.cleaned_data)
        observacao = dados.pop("observacao")
        try:
            # A conciliação roda junto: a conta corrigida não espera o próximo comando.
            with transaction.atomic():
                corrigir_boleto(boleto.pk, Campos(**dados), request.user, observacao)
                conciliar()
        except CorrecaoRecusada as erro:
            for motivo in erro.motivos:
                formulario.add_error(None, motivo)
        else:
            messages.success(request, f"{boleto.arquivo} corrigido e conciliação atualizada.")
            return redirect("boletos")
    contexto = {
        "boleto": boleto,
        "em_revisao": em_revisao,
        "formulario": formulario,
        "correcao": CorrecaoBoleto.objects.filter(boleto=boleto).first(),
    }
    return render(request, "boletos/detalhe.html", contexto)


@require_safe
def pdf(request, pk):
    """Mostra o PDF só se for exatamente o arquivo que foi lido."""
    boleto = get_object_or_404(Boleto, pk=pk)
    if Path(boleto.arquivo).name != boleto.arquivo:
        raise Http404
    try:
        conteudo = (Path(settings.PASTA_BOLETOS) / boleto.arquivo).read_bytes()
    except OSError:
        raise Http404("PDF não encontrado") from None
    if sha256(conteudo).hexdigest() != boleto.hash_sha256:
        raise Http404("O PDF não é o mesmo que foi lido")
    return HttpResponse(conteudo, content_type="application/pdf")
