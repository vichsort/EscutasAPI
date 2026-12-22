"""Perfil, estatísticas, streak e título do mês."""
from datetime import datetime, timedelta, timezone

import pytest

from app.constants import MONTH_TITLE_PRESETS
from app.models import AlbumReview
from tests.contract.contrato import (
    assert_contrato,
    assert_iso_datetime,
    assert_numero,
    assert_objeto_de_textos,
    dados_da,
)

TIERS = ["S", "A", "B", "C", "D", "E"]  # UserStats.vue


def test_perfil(api, user_mock):
    # UserHeader.vue
    assert_contrato(dados_da(api.get(f"/api/users/{user_mock.id}")), {
        "display_name": str,
        "avatar_url": str,
        "joined_at": assert_iso_datetime,
        "current_streak": int,
        "ranks": assert_objeto_de_textos,
    })


def test_perfil_com_id_que_nao_e_uuid_devolve_404(api):
    assert api.get("/api/users/nao-e-uuid").status_code == 404


def test_busca_de_usuarios(api):
    dados = dados_da(api.get("/api/users/search", query_string={"q": "tracie"}))

    assert_contrato(dados, [{"id": str, "display_name": str, "avatar_url": str}])


def test_estatisticas(api, criar_review):
    # UserStats.vue
    criar_review()

    assert_contrato(dados_da(api.get("/api/users/me/stats")), {
        "overview": {
            "total_reviews": int,
            "total_platinums": int,
            "total_artists_reviewed": int,
            "average_score": assert_numero,
        },
        "tier_distribution": {tier: int for tier in TIERS},
        "top_artists": [{"name": str, "count": int}],
    })


def test_distribuicao_por_tier_conta_todas_as_reviews(api, criar_review):
    for i, nota in enumerate([10.0, 8.0, 6.0, 4.0, 2.0, 0.0]):  # uma de cada tier
        criar_review(album_id=f"alb{i}", nota=nota)

    distribuicao = dados_da(api.get("/api/users/me/stats"))["tier_distribution"]

    assert {tier: distribuicao.get(tier) for tier in TIERS} == dict.fromkeys(TIERS, 1)


def test_streak_zera_depois_de_dias_sem_avaliar(api, criar_review, test_db):
    criar_review()
    assert dados_da(api.get("/api/users/me"))["current_streak"] == 1

    # Passam cinco dias sem review nova
    AlbumReview.query.update({"created_at": datetime.now(timezone.utc) - timedelta(days=5)})
    test_db.session.commit()

    assert dados_da(api.get("/api/users/me"))["current_streak"] == 0


def test_titulo_do_mes(api):
    mes = {"month": 4, "year": 2026}

    assert_contrato(dados_da(api.post("/api/me/monthly-title", json={**mes, "title": "Fase do Jazz"})), {"title": str})
    assert dados_da(api.get("/api/users/me/monthly-title", query_string=mes))["title"] == "Fase do Jazz"


def test_titulo_automatico_com_genero_de_nome_longo(api, criar_review, spotify):
    # Gênero real do Spotify; a coluna do título aceita 30 caracteres
    spotify.artist.return_value = {
        **spotify.artist.return_value, "genres": ["new wave of british heavy metal"],
    }
    criar_review(listened_date="15/04/2026")

    dados = dados_da(api.post("/api/me/monthly-title/generate", json={"month": 4, "year": 2026}))

    assert 0 < len(dados["title"]) <= 30


@pytest.mark.parametrize("modelo", MONTH_TITLE_PRESETS)
def test_modelo_de_titulo_cita_o_genero_uma_vez(modelo):
    assert modelo.count("{genre}") == 1
