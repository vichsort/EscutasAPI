"""A conexão é sempre em UTC, mesmo que o fuso padrão do banco seja outro."""
import pytest
from sqlalchemy import text

from app.extensions import cache, db
from app.models import AlbumReview


@pytest.fixture
def banco_em_brasilia(test_db):
    """Muda o fuso padrão do banco e abre conexões novas, que são as que o recebem."""
    banco = db.engine.dialect.identifier_preparer.quote(db.engine.url.database)

    def _executar(comando):
        db.session.remove()
        with db.engine.begin() as conexao:
            conexao.execute(text(f"ALTER DATABASE {banco} {comando}"))
        db.engine.dispose()

    _executar("SET timezone TO 'America/Sao_Paulo'")
    yield
    _executar("RESET timezone")


@pytest.fixture
def api(banco_em_brasilia, auth_client, user_mock, test_db):
    cache.clear()
    user_mock.token_expires_at = 4102444800  # 01/01/2100: a rota não tenta renovar
    test_db.session.commit()
    yield auth_client
    cache.clear()


def test_conexao_em_utc_com_o_banco_em_outro_fuso(banco_em_brasilia):
    with db.engine.connect() as conexao:
        padrao = conexao.execute(text(
            "SELECT unnest(setconfig) FROM pg_db_role_setting s JOIN pg_database d ON d.oid = s.setdatabase "
            "WHERE d.datname = current_database()"
        )).scalars().all()
        assert "TimeZone=America/Sao_Paulo" in padrao
        assert conexao.execute(text("SHOW timezone")).scalar() == "UTC"


def test_review_da_madrugada_guarda_o_instante_e_o_dia(api, test_db):
    resposta = api.post("/api/reviews", json={
        "album": {"name": "Disco", "artist": "Banda"},
        "tracks": [{"name": "Faixa", "track_number": 1, "userScore": 8}],
        "listened_date": "2026-12-22T01:30:00-03:00",
    })
    assert resposta.status_code == 201, resposta.get_json()
    review_id = resposta.get_json()["data"]["id"]

    lida = api.get(f"/api/reviews/{review_id}").get_json()["data"]
    calendario = api.get("/api/users/me/calendar?month=12&year=2026").get_json()["data"]

    assert test_db.session.get(AlbumReview, review_id).created_at.isoformat() == "2026-12-22T04:30:00"
    assert lida["created_at"] == "2026-12-22T04:30:00+00:00"
    assert list(calendario) == ["22"]
