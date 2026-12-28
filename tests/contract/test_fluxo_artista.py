"""Busca, página do artista e platinas."""
from tests.contract.conftest import definir_discografia
from tests.contract.contrato import assert_contrato, dados_da


def _platinas(api):
    return dados_da(api.get("/api/users/me/platinums"))


def _pagina(api):
    return dados_da(api.get("/api/artists/art1/discography"))


def test_busca_de_albuns(api):
    # AlbumCard.vue
    dados = dados_da(api.get("/api/albums/search", query_string={"q": "disco"}))

    assert_contrato(dados, [{"id": str, "name": str, "artist": str, "cover_url": str}])


def test_busca_de_artistas(api):
    # ArtistCard.vue
    dados = dados_da(api.get("/api/artists/search", query_string={"q": "banda"}))

    assert_contrato(dados, [{"id": str, "name": str, "image_url": str}])


def test_pagina_do_artista(api):
    # ArtistHeader.vue, ArtistsView.vue e DiscographyGrid.vue
    assert_contrato(_pagina(api), {
        "artist": {"name": str, "image_url": str, "genres": [str]},
        "stats": {"total_required": int, "completed_count": int, "percentage": int, "is_platinum": bool},
        "discography": [{
            "spotify_album_id": str,
            "clean_name": str,
            "cover_url": str,
            "is_completed": bool,
        }],
    })


def test_toda_a_discografia(api):
    # ArtistDiscographyView.vue e DiscographyGrid.vue
    assert_contrato(dados_da(api.get("/api/artists/art1/discography/full")), {
        "artist": {"name": str},
        "discography": [{
            "spotify_album_id": str,
            "name": str,
            "cover_url": str,
            "is_completed": bool,
            "is_canonical": bool,
        }],
    })


def test_platinas(api, criar_review):
    # PlatinumArtistCard.vue
    criar_review()
    _pagina(api)  # hoje a medalha só é dada ao abrir a página do artista

    assert_contrato(_platinas(api), [{
        "spotify_artist_id": str,
        "artist_name": str,
        "artist_image_url": str,
        "is_platinum": bool,
        "percentage": int,
    }])


def test_completar_a_discografia_da_a_platina(api, criar_review):
    _pagina(api)  # discografia já sincronizada

    criar_review()

    assert [p["spotify_artist_id"] for p in _platinas(api)] == ["art1"]


def test_apagar_a_review_tira_a_platina(api, criar_review):
    review_id = criar_review()["id"]
    _pagina(api)
    assert len(_platinas(api)) == 1

    dados_da(api.delete(f"/api/reviews/{review_id}"))

    assert _platinas(api) == []


def test_platina_e_pagina_do_artista_mostram_o_mesmo_progresso(api, criar_review, spotify):
    # Edições do mesmo disco contam uma vez só na página do artista
    definir_discografia(spotify, {"alb1": "Disco", "alb2": "Disco (Deluxe Edition)"})
    criar_review(album_id="alb1")
    stats = _pagina(api)["stats"]
    assert stats["is_platinum"] is True

    platina = _platinas(api)[0]

    assert {campo: platina[campo] for campo in stats} == stats


def test_avaliar_o_mesmo_album_duas_vezes_nao_passa_de_100_por_cento(api, criar_review):
    criar_review()
    criar_review()
    _pagina(api)

    assert _platinas(api)[0]["percentage"] == 100
