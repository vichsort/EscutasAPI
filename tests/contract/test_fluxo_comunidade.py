"""Comentários, votos, explorar e o que é privado."""
import re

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
        "spotify_album_id": str,
        "review_text": str,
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


def test_aclamados_que_faltam_avaliar(api, criar_review, como_outro):
    criar_review(nota=10.0)

    assert_contrato(dados_da(api.get("/api/explore/bubble", headers=como_outro)), [{
        "id": str, "name": str, "artist": str, "cover_url": str, "reason": str,
    }])


def _ler_do_front(front_src, caminho):
    return (front_src / caminho).read_text(encoding="utf-8")


def test_front_chama_todas_as_rotas_do_explorar(app, front_src):
    chamadas = set(re.findall(r"api\.get\('(/explore/[\w-]+)'\)", _ler_do_front(front_src, "services/explore_service.js")))

    assert chamadas == {r.rule.removeprefix("/api") for r in app.url_map.iter_rules() if r.rule.startswith("/api/explore/")}


def test_explorar_e_busca_sao_telas_separadas_e_abertas(front_src):
    rotas = _ler_do_front(front_src, "router/index.js")
    for nome, caminho in {"explore": "/explore", "search": "/search"}.items():
        linha = next((linha for linha in rotas.splitlines() if f"path: '{caminho}'," in linha), "")
        assert f"name: '{nome}'" in linha
        assert "requiresAuth" not in linha

    menu = dict(re.findall(r"name: '([^']+)',\s*to: '([^']+)'", _ler_do_front(front_src, "constants/link_constants.js")))
    assert (menu.get("Explorar"), menu.get("Buscar")) == ("/explore", "/search")


@pytest.mark.parametrize("rota", ["/api/explore/feed", "/api/explore/trending"])
def test_review_privada_nao_aparece_no_explorar(api, criar_review, rota):
    criar_review(is_private=True)

    assert dados_da(api.get(rota)) == []


def test_busca_nao_mostra_review_privada_de_outro_usuario(api, criar_review, como_outro):
    privada = criar_review(nome="Disco Secreto", is_private=True)

    resultados = dados_da(api.get("/api/search", query_string={"q": "disco secreto"}, headers=como_outro))

    assert privada["id"] not in [r["id"] for r in resultados]
