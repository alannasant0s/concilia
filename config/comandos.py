from django.contrib.auth import get_user_model
from django.core.management.base import CommandError


def adicionar_opcao_usuario(parser):
    parser.add_argument("--usuario", help="nome do usuário responsável")


def buscar_usuario(nome):
    if not nome:
        return None
    Usuario = get_user_model()
    try:
        return Usuario.objects.get_by_natural_key(nome)
    except Usuario.DoesNotExist:
        raise CommandError(f"Usuário não encontrado: {nome}") from None
