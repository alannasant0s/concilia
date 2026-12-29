"""Avisos que este módulo dá aos outros, sem precisar conhecê-los."""

from django.dispatch import Signal

# Enviado dentro da transação da correção: se quem recebe falhar, a correção é desfeita.
boleto_corrigido = Signal()
