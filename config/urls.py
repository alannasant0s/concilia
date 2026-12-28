from django.contrib import admin
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path

from apps.boletos import views as boletos
from apps.categorizacao import views as categorizacao
from apps.conciliacao import views as conciliacao
from config.views import inicio, saude

urlpatterns = [
    path("", inicio, name="inicio"),
    path("entrar/", LoginView.as_view(template_name="entrar.html"), name="entrar"),
    path("sair/", LogoutView.as_view(), name="sair"),
    path("categorias/", categorizacao.lista, name="categorias"),
    path("categorias/<int:codigo>/", categorizacao.detalhe, name="categoria"),
    path("boletos/", boletos.lista, name="boletos"),
    path("boletos/<int:pk>/", boletos.detalhe, name="boleto"),
    path("boletos/<int:pk>/pdf/", boletos.pdf, name="boleto_pdf"),
    path("conciliacao/", conciliacao.lista, name="conciliacoes"),
    path("conciliacao/<int:pk>/", conciliacao.detalhe, name="conciliacao"),
    path("admin/", admin.site.urls),
    path("saude/", saude, name="saude"),
]
