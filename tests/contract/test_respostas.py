"""
Respostas do fluxo principal: presença e tipo de cada campo que o front lê.

Os nomes seguem a regra 2 da Frente B (docs/todo.md): o id do artista sai sempre
como `spotify_artist_id`. Ao mudar um campo aqui, mude também quem o lê no front.
"""
import pytest

from tests.contract.contrato import (
    assert_contrato,
    assert_inteiro_ou_nulo,
    assert_iso_datetime,
    assert_numero,
    assert_objeto_de_textos,
    dados_da,
)

# Os testes usam um usuário com nome e avatar; no Spotify os dois podem ser nulos
AUTOR = {"id": str, "display_name": str, "avatar_url": str}

# ArtistLinks.vue: um link por artista
ARTISTAS = [{"id": str, "name": str}]

# useReviewDetails.js, DetailsView.vue, ReviewHeader.vue, ReviewExportCard.vue
REVIEW_COMPLETA = {
    "id": str,
    "user_id": str,
    "author": AUTOR,
    "spotify_album_id": str,
    "spotify_artist_id": str,
    "album_name": str,
    "artist_name": str,
    "artists": ARTISTAS,
    "cover_url": str,
    "review_text": str,
    "average_score": assert_numero,
    "tier": str,
    "created_at": assert_iso_datetime,
    "is_private": bool,
    "tracks": [{
        "id": str,
        "track_name": str,
        "disc_number": assert_inteiro_ou_nulo,
        "track_number": int,
        "score": assert_numero,
        "is_ignored": bool,
    }],
}

# ReviewListItem.vue, SidebarRecentReviews.vue
REVIEW_NA_LISTA = {
    "id": str,
    "album_name": str,
    "artist_name": str,
    "cover_url": str,
    "average_score": assert_numero,
    "tier": str,
    "created_at": assert_iso_datetime,
}

# AlbumCard.vue, CreateReviewModal.vue
ALBUM_NO_CARD = {"id": str, "name": str, "artist": str, "cover_url": str}


# AlbumCuration.vue; my_vote é nulo para quem não votou
CURADORIA = {
    "is_canonical": bool,
    "counts_for_platinum": bool,
    "my_vote": type(None),
    "votes_for": int,
    "votes_against": int,
}


def test_me(api):
    # UserHeader.vue; `id` é comparado com o user_id da review para saber quem é o dono
    assert_contrato(dados_da(api.get("/api/me")), {
        "id": str,
        "display_name": str,
        "avatar_url": str,
        "joined_at": assert_iso_datetime,
        "current_streak": int,
        "ranks": assert_objeto_de_textos,
    })


def test_now_playing(api):
    # NowPlayingCard.vue e NowPlayingMenu.vue
    assert_contrato(dados_da(api.get("/api/me/now-playing")), {
        "is_playing": bool,
        "track_id": str,
        "track_name": str,
        "album": {**ALBUM_NO_CARD, "spotify_artist_id": str, "artists": ARTISTAS},
        "artists": [{"id": str, "name": str}],
    })


def test_now_playing_sem_musica_devolve_null(api, spotify):
    # HomeView.vue esconde o card com v-if="nowPlaying"
    spotify.current_user_playing_track.return_value = None

    assert dados_da(api.get("/api/me/now-playing")) is None


def test_suggestions(api):
    # HomeView.vue
    assert_contrato(dados_da(api.get("/api/me/suggestions")), [ALBUM_NO_CARD])


def test_sugestoes_de_platina(api, spotify):
    # PlatinumSuggestions.vue
    spotify.current_user_top_artists.return_value = {"items": [{"id": "art1", "name": "Banda"}]}

    assert_contrato(dados_da(api.get("/api/me/suggestions/platinums")), [{
        "spotify_artist_id": str,
        "artist_name": str,
        "total_required": int,
        "completed_count": int,
        "suggested_albums": [{"spotify_album_id": str, "clean_name": str, "cover_url": str}],
    }])


def test_detalhes_do_album(api):
    # CreateView.vue, ReviewHeader.vue, drafts_store.js (initDraft)
    assert_contrato(dados_da(api.get("/api/albums/alb1")), {
        **ALBUM_NO_CARD,
        "spotify_artist_id": str,
        "artists": ARTISTAS,
        "curation": CURADORIA,
        "release_date": str,
        "tracks": [{
            "id": str,
            "name": str,
            "disc_number": int,
            "track_number": int,
            "duration_ms": int,
            "suggested_ignore": bool,
        }],
    })


def test_criar_review(criar_review):
    assert_contrato(criar_review(), REVIEW_COMPLETA)


def test_detalhes_da_review(api, criar_review):
    review_id = criar_review()["id"]

    assert_contrato(dados_da(api.get(f"/api/reviews/{review_id}")), REVIEW_COMPLETA)


def test_dono_da_review_tem_o_mesmo_id_do_me(api, criar_review):
    # useReviewDetails.js: isOwner = authStore.user.id === review.user_id
    assert criar_review()["user_id"] == dados_da(api.get("/api/me"))["id"]


def test_review_devolve_o_artista_enviado(api, criar_review):
    review_id = criar_review()["id"]

    assert dados_da(api.get(f"/api/reviews/{review_id}"))["spotify_artist_id"] == "art1"


@pytest.mark.parametrize("alteracao", [{"review_text": "Mudei de ideia"}, {"is_private": True}])
def test_editar_review(api, criar_review, alteracao):
    # handleSaveText e handleTogglePrivacy: a resposta substitui a review na tela
    review_id = criar_review()["id"]

    dados = dados_da(api.put(f"/api/reviews/{review_id}", json=alteracao))

    assert_contrato(dados, REVIEW_COMPLETA)
    assert {campo: dados[campo] for campo in alteracao} == alteracao


def test_mudar_a_data_pelo_calendario(api, criar_review):
    # CalendarView.vue: ao soltar o álbum em outro dia, envia a data como dd/mm/aaaa
    review_id = criar_review(listened_date="15/04/2026")["id"]

    dados = dados_da(api.put(f"/api/reviews/{review_id}", json={"listened_date": "17/04/2026"}))

    assert_contrato(dados, REVIEW_COMPLETA)
    calendario = dados_da(api.get("/api/users/me/calendar", query_string={"month": 4, "year": 2026}))
    assert [review["id"] for review in calendario["17"]] == [review_id]
    assert list(calendario) == ["17"]


def test_editar_nota_com_o_id_devolvido_pela_api(api, criar_review):
    review = criar_review(nota=8.0)
    faixa = review["tracks"][0]

    dados = dados_da(api.put(f"/api/reviews/{review['id']}", json={
        "tracks": [{"id": faixa["id"], "userScore": 2.0}],
    }))

    notas = {f["id"]: f["score"] for f in dados["tracks"]}
    assert notas[faixa["id"]] == 2.0


def test_lista_de_reviews(api, criar_review):
    criar_review()

    resposta = api.get("/api/users/me/reviews")

    assert_contrato(dados_da(resposta), [REVIEW_NA_LISTA])
    # useLibrary.js: total e has_next saem daqui
    assert_contrato(resposta.get_json()["meta"], {"total_items": int, "total_pages": int})


def test_calendario(api, criar_review):
    # CalendarMonth.vue busca pelo dia em texto; TierlistView.vue agrupa por tier
    criar_review(listened_date="15/04/2026")

    dados = dados_da(api.get("/api/users/me/calendar", query_string={"month": 4, "year": 2026}))

    assert_contrato(dados, {"15": [{
        "id": str,
        "album_name": str,
        "cover_url": str,
        "average_score": assert_numero,
        "tier": str,
        "created_at": assert_iso_datetime,
    }]})


def test_busca_rapida(api, criar_review):
    # BlogMentionDropdown.vue: cada tipo usa ids diferentes para montar o link
    criar_review(nome="Disco")

    dados = dados_da(api.get("/api/search", query_string={"q": "disco", "limit": 3}))

    comuns = {"id": str, "name": str, "subtitle": str}
    contratos = {
        "ARTIST": {**comuns, "image_url": str},
        "ALBUM": {**comuns, "image_url": str, "spotify_artist_id": str},
        "TRACK": {**comuns, "image_url": str, "spotify_album_id": str, "spotify_artist_id": str},
        "REVIEW": comuns,
    }
    por_tipo = {item["type"]: item for item in dados}
    assert set(por_tipo) == set(contratos)
    for tipo, contrato in contratos.items():
        assert_contrato(por_tipo[tipo], contrato)
