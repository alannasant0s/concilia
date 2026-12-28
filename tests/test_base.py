from unittest.mock import patch

import pytest
from django.db import OperationalError, connection


@pytest.mark.django_db
def test_saude_responde_ok_com_o_banco_ativo(client):
    resposta = client.get("/saude/")

    assert resposta.status_code == 200
    assert resposta.json() == {"situacao": "ok", "banco": "ok"}


def test_saude_devolve_erro_sem_o_banco(client):
    with patch("config.views.connection.cursor", side_effect=OperationalError("sem conexão")):
        resposta = client.get("/saude/")

    assert resposta.status_code == 503
    assert resposta.json()["situacao"] == "erro"


@pytest.mark.django_db
def test_banco_usado_e_postgresql():
    with connection.cursor() as cursor:
        cursor.execute("SELECT version()")
        versao = cursor.fetchone()[0]

    assert versao.startswith("PostgreSQL")


@pytest.mark.django_db
def test_login_do_admin_abre(client):
    resposta = client.get("/admin/login/")

    assert resposta.status_code == 200
    assert 'name="username"' in resposta.content.decode()
