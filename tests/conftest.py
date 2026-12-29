import pytest


@pytest.fixture(autouse=True)
def sem_api_real(settings):
    """Nenhum teste usa as chaves do .env, mesmo que elas existam neste computador."""
    settings.CATEGORIZADOR = "simulado"
    settings.CATEGORIZACAO_MODELO = ""
    settings.ANTHROPIC_API_KEY = ""
    settings.GEMINI_API_KEY = ""
    settings.CATEGORIZACAO_LIMITE = ""  # cada versão usa o seu limite
