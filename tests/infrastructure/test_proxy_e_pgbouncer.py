"""Opções de ambiente para rodar atrás de proxy e de PgBouncer."""
import pytest
from flask import request
from sqlalchemy import text

import config
from app import create_app
from app.extensions import db, limiter


@pytest.fixture
def novo_app(monkeypatch, app):
    def _criar(**opcoes):
        for nome, valor in opcoes.items():
            monkeypatch.setattr(config.TestingConfig, nome, valor)
        return create_app('testing')

    limiter.reset()
    yield _criar
    limiter.reset()


def _login(cliente, encaminhado):
    """Sem code: conta no limite e para antes do Spotify."""
    return cliente.get("/api/auth/callback", headers={"X-Forwarded-For": encaminhado}).status_code


def test_atras_de_proxy_cada_ip_tem_a_sua_cota_de_login(novo_app):
    cliente = novo_app(TRUSTED_PROXY_COUNT=1).test_client()

    # O proxy acrescenta o IP real no fim; o que o cliente mandou antes não vale
    status = [_login(cliente, f"9.9.9.{i}, 1.1.1.1") for i in range(21)]
    assert 429 not in status[:20]
    assert status[20] == 429
    assert _login(cliente, "2.2.2.2") != 429


def test_desligado_o_ip_forjado_nao_da_cota_nova(novo_app):
    cliente = novo_app().test_client()

    status = [_login(cliente, f"9.9.9.{i}") for i in range(21)]
    assert 429 not in status[:20]
    assert status[20] == 429


def _login_real_ip(cliente, ip):
    return cliente.get("/api/auth/callback", headers={"X-Real-IP": ip} if ip else {}).status_code


def test_com_x_real_ip_cada_ip_tem_a_sua_cota_de_login(novo_app):
    cliente = novo_app(TRUST_X_REAL_IP=True).test_client()

    status = [_login_real_ip(cliente, "1.1.1.1") for _ in range(21)]
    assert 429 not in status[:20]
    assert status[20] == 429
    assert _login_real_ip(cliente, "2.2.2.2") != 429


def test_x_real_ip_desligado_e_ignorado(novo_app):
    cliente = novo_app().test_client()

    status = [_login_real_ip(cliente, f"9.9.9.{i}") for i in range(21)]
    assert 429 not in status[:20]
    assert status[20] == 429


@pytest.mark.parametrize("valor", [None, "", "nao-e-ip"])
def test_x_real_ip_ausente_ou_invalido_usa_o_ip_da_conexao(novo_app, valor):
    novo = novo_app(TRUST_X_REAL_IP=True)
    novo.add_url_rule("/ip", view_func=lambda: request.remote_addr)

    cabecalhos = {} if valor is None else {"X-Real-IP": valor}
    assert novo.test_client().get("/ip", headers=cabecalhos).text == "127.0.0.1"


@pytest.mark.parametrize("valor, esperado", [(None, 0), ("", 0), ("0", 0), ("2", 2)])
def test_quantidade_de_proxies_vem_do_ambiente(monkeypatch, valor, esperado):
    monkeypatch.delenv("TRUSTED_PROXY_COUNT", raising=False)
    if valor is not None:
        monkeypatch.setenv("TRUSTED_PROXY_COUNT", valor)
    assert config._proxy_count() == esperado


@pytest.mark.parametrize("valor", ["-1", "sim", "1.5"])
def test_quantidade_invalida_impede_de_subir(monkeypatch, valor):
    monkeypatch.setenv("TRUSTED_PROXY_COUNT", valor)
    with pytest.raises(RuntimeError, match="TRUSTED_PROXY_COUNT"):
        config._proxy_count()


def test_por_padrao_o_fuso_vai_na_conexao(app):
    assert app.config["SQLALCHEMY_ENGINE_OPTIONS"]["connect_args"] == {"options": "-c timezone=UTC"}
    with db.engine.connect() as conexao:
        assert conexao.execute(text("SHOW timezone")).scalar() == "UTC"


def test_sem_options_cada_transacao_fica_em_utc(novo_app):
    novo = novo_app(DATABASE_DISABLE_OPTIONS=True)
    assert "options" not in novo.config["SQLALCHEMY_ENGINE_OPTIONS"]["connect_args"]
    assert novo.config["SQLALCHEMY_ENGINE_OPTIONS"]["hide_parameters"] is True

    with novo.app_context(), db.engine.connect() as conexao:
        # A conexão do pool pode chegar com outro fuso
        conexao.execute(text("SET timezone TO 'America/Sao_Paulo'"))
        conexao.commit()
        assert conexao.execute(text("SHOW timezone")).scalar() == "UTC"
        gravado = conexao.execute(text(
            "SELECT CAST(CAST('2026-12-23T02:30:00+00:00' AS timestamptz) AS timestamp)"
        )).scalar()
        assert gravado.isoformat() == "2026-12-23T02:30:00"
        db.engine.dispose()

    # Só a cópia deste app muda
    assert config.TestingConfig.SQLALCHEMY_ENGINE_OPTIONS["connect_args"]
