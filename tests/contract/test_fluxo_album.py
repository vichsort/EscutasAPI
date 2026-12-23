"""Página do álbum: AlbumView.vue e a barra lateral de "criar review"."""
import re

from tests.contract.contrato import assert_contrato, assert_iso_datetime, assert_numero, dados_da

# ReviewListItem.vue com show-author
REVIEW_COM_AUTOR = {
    "id": str,
    "user_id": str,
    "author": {"id": str, "display_name": str, "avatar_url": str},
    "review_text": str,
    "average_score": assert_numero,
    "tier": str,
    "created_at": assert_iso_datetime,
    "is_private": bool,
}

# albums_store.js: fetchAlbumReviews
META = {
    "page": int,
    "total_items": int,
    "has_next": bool,
    # AlbumHeader.vue, quando não há detalhes do Spotify (visitante)
    "album": {
        "id": str, "name": str, "artist": str, "cover_url": str, "spotify_artist_id": str, "release_date": str,
        "artists": [{"id": str, "name": str}],
    },
    # AlbumCommunityScore.vue
    "community": {"average_score": assert_numero, "review_count": int},
}


def test_pagina_do_album(api, criar_review):
    api.get("/api/albums/alb1")  # a tela de criar review sempre abre o álbum antes, e ele fica no banco
    criar_review()

    resposta = api.get("/api/albums/alb1/reviews", query_string={"page": 1, "per_page": 10})

    assert_contrato(dados_da(resposta), [REVIEW_COM_AUTOR])
    assert_contrato(resposta.get_json()["meta"], META)


def test_pagina_do_album_para_visitante(api, app, criar_review):
    api.get("/api/albums/alb1")
    criar_review()
    criar_review(is_private=True)

    resposta = app.test_client().get("/api/albums/alb1/reviews", query_string={"page": 1, "per_page": 10})

    assert_contrato(dados_da(resposta), [REVIEW_COM_AUTOR])
    assert_contrato(resposta.get_json()["meta"], META)
    assert resposta.get_json()["meta"]["total_items"] == 1


def test_album_sem_review_ainda_abre(api):
    resposta = api.get("/api/albums/alb1/reviews")

    assert dados_da(resposta) == []
    assert_contrato(resposta.get_json()["meta"], {"community": {"average_score": type(None), "review_count": int}})


def test_mencao_de_album_e_de_faixa_abrem_a_pagina_do_album(front_src):
    codigo = (front_src / "constants" / "link_constants.js").read_text(encoding="utf-8")
    rotas = dict(re.findall(r"(ALBUM|TRACK): .*?name: '([\w-]+)'", codigo))

    assert rotas == {"ALBUM": "album", "TRACK": "album"}


def test_pagina_do_album_nao_exige_login(front_src):
    rotas = (front_src / "router" / "index.js").read_text(encoding="utf-8")
    linha = next((linha for linha in rotas.splitlines() if "path: '/albums/:id'," in linha), "")

    assert "name: 'album'" in linha
    assert "requiresAuth" not in linha


def test_criar_album_fora_do_spotify(api, front_src):
    # CreateAlbumView.vue: depois de criar, abre a avaliação pelo spotify_album_id
    payload = {
        "name": "Demo", "artist_name": "Garagem", "cover_url": None,
        "tracks": [{"name": "Um", "track_number": 1, "duration_ms": None}],
    }

    criado = dados_da(api.post("/api/albums/custom", json=payload), status=201)

    assert_contrato(criado, {"spotify_album_id": str})
    tela = (front_src / "views" / "albums" / "CreateAlbumView.vue").read_text(encoding="utf-8")
    assert "spotify_album_id" in tela
    rotas = (front_src / "router" / "index.js").read_text(encoding="utf-8")
    linha = next(linha for linha in rotas.splitlines() if "path: '/albums/new'," in linha)
    assert "requiresAuth: true" in linha


def test_voto_de_curadoria(api):
    # albums_store.js (submitCuration): a resposta substitui `curation` e `is_canonical` do álbum na tela
    api.get("/api/albums/alb1")
    curadoria = {"is_canonical": bool, "counts_for_platinum": bool, "votes_for": int, "votes_against": int}

    votado = dados_da(api.post("/api/albums/alb1/curate", json={"is_canonical": False}))
    assert_contrato(votado, {**curadoria, "my_vote": bool})
    retirado = dados_da(api.delete("/api/albums/alb1/curate"))
    assert_contrato(retirado, {**curadoria, "my_vote": type(None)})
    assert dados_da(api.get("/api/albums/alb1"))["curation"] == retirado
