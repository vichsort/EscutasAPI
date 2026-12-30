"""Tierlist por período (TierlistView.vue) e playlist de um tier (TierPlaylistModal.vue)."""
import re

from tests.contract.contrato import assert_contrato, dados_da

PEDIDO = {"tier": "S", "period": "2026-04"}


def test_reviews_do_periodo_tem_o_que_a_tierlist_usa(api, criar_review):
    criar_review(listened_date="15/04/2026", nota=10.0)
    criar_review(album_id="alb2", listened_date="15/05/2026")

    resposta = api.get("/api/users/me/reviews", query_string={
        "page": 1, "per_page": 100, "start_date": "2026-04-01", "end_date": "2026-04-30"})
    reviews = dados_da(resposta)

    assert len(reviews) == 1
    assert_contrato(reviews, [{"id": str, "spotify_album_id": str, "album_name": str, "artist_name": str,
                               "cover_url": str, "average_score": float, "tier": str, "is_private": bool,
                               "created_at": str}])
    assert resposta.get_json()["meta"]["total_pages"] == 1


def test_playlist_antes_e_depois_de_criar(api, criar_review):
    criar_review(listened_date="15/04/2026", nota=10.0)

    antes = dados_da(api.get("/api/tier-playlists", query_string=PEDIDO))
    assert (antes["name"], antes["playlist_url"], antes["is_generating"]) == (None, None, False)

    salva = dados_da(api.post("/api/tier-playlists", json={**PEDIDO, "name": "S de abril"}))
    assert_contrato(salva, {"name": str, "playlist_url": str, "playlist_status": str, "is_generating": bool})
    assert dados_da(api.get("/api/tier-playlists", query_string=PEDIDO)) == salva


def test_limites_e_situacoes_iguais_no_front(front_src):
    from app.models.playlist_record import PLAYLIST_STATUSES
    from app.schemas.tier_playlist import PLAYLIST_NAME_MAX_LENGTH

    codigo = (front_src / "constants" / "tier_playlist_constants.js").read_text(encoding="utf-8")

    assert not [valor for valor in PLAYLIST_STATUSES if not re.search(rf"\b{valor}\b", codigo)]
    assert f"PLAYLIST_NAME_MAX_LENGTH = {PLAYLIST_NAME_MAX_LENGTH}" in codigo
