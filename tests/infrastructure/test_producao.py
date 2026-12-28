"""O que protege a API publicada: chave do JWT, conexões do banco e a configuração do run.py."""
import pytest

import config
from app import create_app

CHAVE_BOA = "k" * config.JWT_SECRET_MIN_LENGTH


@pytest.mark.parametrize("chave", [None, "", config.Config.DEFAULT_JWT_SECRET_KEY, "curta"])
def test_producao_nao_sobe_com_chave_fraca(monkeypatch, chave):
    monkeypatch.setattr(config.ProductionConfig, "JWT_SECRET_KEY", chave)
    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        create_app("production")


def test_flask_config_escolhe_a_producao(monkeypatch):
    monkeypatch.setattr(config.ProductionConfig, "JWT_SECRET_KEY", CHAVE_BOA)
    monkeypatch.setattr(config.ProductionConfig, "SQLALCHEMY_DATABASE_URI", "postgresql://u:s@localhost/x")
    monkeypatch.setenv("FLASK_CONFIG", "production")

    app = create_app(None)

    assert app.debug is False
    # O Neon fecha as conexões paradas quando hiberna
    assert app.config["SQLALCHEMY_ENGINE_OPTIONS"]["pool_pre_ping"] is True
