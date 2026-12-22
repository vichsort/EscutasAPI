"""A streak vencida aparece como 0 em toda leitura, sem depender de uma review nova."""
from datetime import datetime, timedelta, timezone

import pytest

from app.constants import USER_RANKS
from app.models import AlbumReview, User

LEVEL_1 = USER_RANKS["STREAK"]["LEVEL_1"]
STREAK = LEVEL_1["min"]


@pytest.fixture
def ultima_review(user_mock, test_db):
    """Usuário com a streak gravada e a última review há `dias` dias."""
    def _ultima(dias):
        user_mock.current_streak = STREAK
        user_mock.longest_streak = STREAK
        user_mock.token_expires_at = 4102444800  # 01/01/2100: a rota não tenta renovar
        test_db.session.add(AlbumReview(
            user_id=user_mock.id, spotify_album_id="alb1", album_name="Disco", artist_name="Banda",
            created_at=datetime.now(timezone.utc) - timedelta(days=dias),
        ))
        test_db.session.commit()
        return str(user_mock.id)
    return _ultima


def _ler(client, user_id):
    perfis = [client.get(url).get_json()["data"] for url in ("/api/me", f"/api/users/{user_id}")]
    overview = client.get(f"/api/users/{user_id}/stats").get_json()["data"]["overview"]
    return perfis, overview


def test_streak_vencida_e_zero_em_toda_leitura(auth_client, ultima_review):
    user_id = ultima_review(dias=3)

    perfis, overview = _ler(auth_client, user_id)

    assert [p["current_streak"] for p in perfis] == [0, 0]
    assert [p["ranks"].get("streak") for p in perfis] == [USER_RANKS["STREAK"].get("DEFAULT")] * 2
    assert overview["current_streak"] == 0
    assert overview["longest_streak"] == STREAK


@pytest.mark.parametrize("dias", [0, 1])
def test_streak_viva_continua_igual(auth_client, ultima_review, dias):
    user_id = ultima_review(dias)

    perfis, overview = _ler(auth_client, user_id)

    assert [p["current_streak"] for p in perfis] == [STREAK, STREAK]
    assert [p["ranks"]["streak"] for p in perfis] == [LEVEL_1["title"]] * 2
    assert overview["current_streak"] == STREAK
