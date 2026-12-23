"""Os testes nunca podem usar o banco nem o Redis de desenvolvimento."""
import json
import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]

DEV = "postgresql://u:s@localhost:5432/dev_ficticio"
TESTE = "postgresql://u:s@localhost:55432/teste_ficticio"

# Cria o app e mostra a config escolhida, sem abrir conexão
MOSTRAR_CONFIG = """
import json, sys
from app import create_app
from app.extensions import db
app = create_app(sys.argv[1])
with app.app_context():
    print(json.dumps({
        "banco": db.engine.url.render_as_string(hide_password=False),
        "cache": app.config["CACHE_TYPE"],
        "limiter": app.config["RATELIMIT_STORAGE_URI"],
    }))
"""


def rodar(args, **env):
    # Variável vazia continua definida: o load_dotenv() não a sobrescreve com a do .env
    return subprocess.run(
        [sys.executable, *args], cwd=RAIZ, env={**os.environ, **env},
        capture_output=True, text=True, timeout=60,
    )


def criar_app(nome, **env):
    return rodar(["-c", MOSTRAR_CONFIG, nome], **env)


def test_config_de_testes_usa_test_database_url_e_ignora_redis():
    resultado = criar_app(
        "testing", DATABASE_URL=DEV, TEST_DATABASE_URL=TESTE, REDIS_URL="redis://redis.invalid:6379/0",
    )

    assert resultado.returncode == 0, resultado.stderr
    assert json.loads(resultado.stdout) == {"banco": TESTE, "cache": "SimpleCache", "limiter": "memory://"}


def test_config_de_testes_nao_recorre_a_database_url():
    resultado = criar_app("testing", DATABASE_URL=DEV, TEST_DATABASE_URL="")

    assert resultado.returncode != 0
    assert "TEST_DATABASE_URL" in resultado.stderr


def test_app_de_desenvolvimento_continua_usando_database_url():
    resultado = criar_app("development", DATABASE_URL=DEV, TEST_DATABASE_URL=TESTE)

    assert resultado.returncode == 0, resultado.stderr
    assert json.loads(resultado.stdout)["banco"] == DEV


@pytest.mark.parametrize("url_de_teste, mensagem", [
    ("", "docker run"),
    ("{dev}", "mesmo banco"),
    # Mesmo banco escrito de outro jeito: outro driver, outro usuário, outro nome para o host
    ("postgresql+psycopg2://outro:x@localhost:{porta}/dev_ficticio", "mesmo banco"),
])
def test_pytest_recusa_sem_abrir_conexao(url_de_teste, mensagem):
    # Faz o papel do banco de desenvolvimento e registra quem tentar conectar
    with socket.create_server(("127.0.0.1", 0)) as banco:
        porta = banco.getsockname()[1]
        dev = f"postgresql://u:s@127.0.0.1:{porta}/dev_ficticio?connect_timeout=2"

        resultado = rodar(
            ["-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/integrations/test_me_api.py"],
            DATABASE_URL=dev, TEST_DATABASE_URL=url_de_teste.format(dev=dev, porta=porta),
        )

        banco.setblocking(False)
        with pytest.raises(BlockingIOError):
            banco.accept()

    saida = resultado.stdout + resultado.stderr
    assert resultado.returncode == 4, saida
    assert "TEST_DATABASE_URL" in saida and mensagem in saida
