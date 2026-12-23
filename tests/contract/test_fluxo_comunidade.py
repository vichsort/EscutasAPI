"""Comentários, votos, explorar e o que é privado."""
import pytest

from tests.contract.contrato import assert_contrato, assert_iso_datetime, assert_numero, dados_da

COMENTARIO = {"id": str, "user_id": str, "author_name": str, "content": str, "created_at": assert_iso_datetime}
CONTAGEM = {"upvotes": int, "downvotes": int, "score": int}

ALBUM_EM_DESTAQUE = {
    "spotify_album_id": str,
    "name": str,
    "artist": str,
    "cover_url": str,
    "review_count": int,
    "average_score": assert_numero,
}


@pytest.fixture
def comentar(api, criar_review):
    review_id = criar_review()["id"]

    def _comentar():
        payload = {"target_id": review_id, "target_type": "REVIEW", "content": "Concordo"}
        return review_id, dados_da(api.post("/api/interactions/comment", json=payload), status=201)

    return _comentar


def test_comentar(comentar):
    assert_contrato(comentar()[1], COMENTARIO)


def test_lista_de_comentarios(api, comentar):
    review_id, _ = comentar()

    resposta = api.get(f"/api/interactions/REVIEW/{review_id}/comments", query_string={"page": 1, "per_page": 10})

    assert_contrato(dados_da(resposta), [COMENTARIO])
    assert_contrato(resposta.get_json()["meta"], {"total_items": int, "total_pages": int})


def test_apagar_comentario(api, comentar):
    review_id, comentario = comentar()

    dados_da(api.delete(f"/api/interactions/comment/{comentario['id']}"))

    assert dados_da(api.get(f"/api/interactions/REVIEW/{review_id}/comments")) == []


def test_votar(api, criar_review):
    # interaction_store.js guarda response.counts
    review_id = criar_review()["id"]
    voto = {"target_id": review_id, "target_type": "REVIEW", "value": 1}

    assert_contrato(dados_da(api.post("/api/interactions/vote", json=voto)), {"action": str, "counts": CONTAGEM})
    assert_contrato(dados_da(api.get(f"/api/interactions/REVIEW/{review_id}/votes")), CONTAGEM)


def test_albuns_em_alta(api, criar_review):
    criar_review()

    assert_contrato(dados_da(api.get("/api/explore/trending")), [ALBUM_EM_DESTAQUE])


def test_hall_da_fama(api, criar_review):
    for _ in range(3):  # HALL_OF_FAME_MIN_REVIEWS
        criar_review()

    assert_contrato(dados_da(api.get("/api/explore/hall-of-fame")), [ALBUM_EM_DESTAQUE])


def test_feed_global(api, criar_review):
    criar_review()

    assert_contrato(dados_da(api.get("/api/explore/feed")), [{
        "id": str,
        "user_id": str,
        "author": {"id": str, "display_name": str, "avatar_url": str},
        "album_name": str,
        "artist_name": str,
        "cover_url": str,
        "average_score": assert_numero,
        "tier": str,
        "created_at": assert_iso_datetime,
    }])


def test_top_avaliadores(api, criar_review):
    criar_review()

    assert_contrato(dados_da(api.get("/api/explore/top-reviewers")), [{
        "user_id": str,
        "display_name": str,
        "avatar_url": str,
        "review_count": int,
    }])


@pytest.mark.parametrize("rota", ["/api/explore/feed", "/api/explore/trending"])
def test_review_privada_nao_aparece_no_explorar(api, criar_review, rota):
    criar_review(is_private=True)

    assert dados_da(api.get(rota)) == []


def test_busca_nao_mostra_review_privada_de_outro_usuario(api, criar_review, como_outro):
    privada = criar_review(nome="Disco Secreto", is_private=True)

    resultados = dados_da(api.get("/api/search", query_string={"q": "disco secreto"}, headers=como_outro))

    assert privada["id"] not in [r["id"] for r in resultados]
