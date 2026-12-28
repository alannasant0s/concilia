import pytest


@pytest.fixture(autouse=True)
def sem_api_real(settings):
    """Nenhum teste usa a chave do .env, mesmo que ela exista neste computador."""
    settings.CATEGORIZADOR = "simulado"
    settings.ANTHROPIC_API_KEY = ""
    settings.CATEGORIZACAO_LIMITE = "0.80"
