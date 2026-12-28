from django.db import Error, connection
from django.http import JsonResponse


def saude(request):
    """Informa se a aplicação está no ar e consegue consultar o banco."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Error:
        return JsonResponse({"situacao": "erro", "banco": "indisponível"}, status=503)
    return JsonResponse({"situacao": "ok", "banco": "ok"})
