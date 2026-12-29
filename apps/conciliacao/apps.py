from django.apps import AppConfig


class ConciliacaoConfig(AppConfig):
    name = "apps.conciliacao"
    verbose_name = "Conciliação"

    def ready(self):
        from apps.boletos.sinais import boleto_corrigido
        from apps.conciliacao.servico import conciliar_apos_correcao

        boleto_corrigido.connect(conciliar_apos_correcao)
