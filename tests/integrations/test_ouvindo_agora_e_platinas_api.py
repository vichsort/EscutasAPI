"""Menu do "Ouvindo agora" (posts que mencionam o disco) e sugestões de platina."""
from datetime import datetime, timezone

import pytest

from app.exceptions import SpotifyAPIError
from app.extensions import cache
from app.models import Album, AlbumReview, Artist, BlogPost, BlogPostMention, User, UserPlatinum
from app.services import ArtistService

AGORA = datetime.now(timezone.utc)


@pytest.fixture(autouse=True)
def cache_limpo(app):
    cache.clear()
    yield
    cache.clear()


# --- Posts que mencionam ---

@pytest.fixture
def postar(test_db, user_mock):
    def _postar(titulo, *mencoes, status="PUBLISHED", dia=1):
        post = BlogPost(user_id=user_mock.id, title=titulo, slug=titulo, content="<p>oi</p>",
                        status=status, published_at=datetime(2026, 1, dia))
        post.mentions = [
            BlogPostMention(target_type=tipo, target_id=str(alvo), spotify_album_id=album)
            for tipo, alvo, album in mencoes
        ]
        test_db.session.add(post)
        test_db.session.commit()
        return post
    return _postar


def _busca(client, **params):
    resposta = client.get("/api/blog", query_string=params)
    assert resposta.status_code == 200, resposta.get_json()
    dados = resposta.get_json()["data"]
    return [p["title"] for p in dados["items"]], dados["total"]


def test_visitante_acha_posts_pelo_album_faixa_e_artistas(client, postar):
    postar("album", ("ALBUM", "alb1", None), dia=5)
    postar("outra-faixa-do-album", ("TRACK", "t9", "alb1"), dia=4)
    postar("faixa", ("TRACK", "t1", None), dia=3)
    postar("artista", ("ARTIST", "art2", None), dia=2)
    postar("outro-disco", ("ALBUM", "alb2", None), ("ARTIST", "art9", None))
    postar("sem-mencao")

    assert _busca(client, album_id="alb1") == (["album", "outra-faixa-do-album"], 2)
    assert _busca(client, track_id="t1") == (["faixa"], 1)
    assert _busca(client, album_id="alb1", track_id="t1", artist_id=["art1", "art2"]) == (
        ["album", "outra-faixa-do-album", "faixa", "artista"], 4)


def test_o_tipo_da_mencao_conta(client, postar):
    postar("artista-com-o-mesmo-id", ("ARTIST", "x1", None))

    assert _busca(client, album_id="x1", track_id="x1") == ([], 0)


def test_post_com_varias_mencoes_aparece_uma_vez_e_pagina(client, postar):
    postar("um", ("ALBUM", "alb1", None), ("TRACK", "t1", "alb1"), ("ARTIST", "art1", None), dia=2)
    postar("dois", ("ALBUM", "alb1", None))
    filtro = {"album_id": "alb1", "track_id": "t1", "artist_id": "art1", "per_page": 1}

    assert _busca(client, **filtro) == (["um"], 2)
    assert _busca(client, **filtro, page=2) == (["dois"], 2)


@pytest.mark.parametrize("status", ["DRAFT", "ARCHIVED"])
def test_nao_publicado_nao_aparece_nem_conta_nem_para_o_dono(auth_client, postar, status):
    postar("escondido", ("ALBUM", "alb1", None), status=status)

    assert _busca(auth_client, album_id="alb1") == ([], 0)


def test_mencao_a_review_do_album_so_vale_se_ela_for_publica(client, test_db, user_mock, postar):
    reviews = [
        AlbumReview(user_id=user_mock.id, spotify_album_id="alb1", album_name="D", artist_name="B", is_private=privada)
        for privada in (False, True)
    ]
    test_db.session.add_all(reviews)
    test_db.session.commit()
    postar("cita-publica", ("REVIEW", reviews[0].id, None))
    postar("cita-privada", ("REVIEW", reviews[1].id, None))

    assert _busca(client, album_id="alb1") == (["cita-publica"], 1)


def test_filtro_vazio_nao_devolve_todos_os_posts(client, postar):
    postar("qualquer", ("ALBUM", "alb1", None))

    assert _busca(client, album_id="") == ([], 0)
    assert _busca(client) == (["qualquer"], 1)


# --- Reviews do próprio usuário no álbum ---

def test_as_proprias_reviews_vem_antes_e_a_privada_alheia_nao_conta(auth_client, test_db, user_mock):
    outro = User(spotify_id="outro", access_token="t", refresh_token="r")
    test_db.session.add(outro)
    test_db.session.flush()

    def review(user, dia, privada=False):
        return AlbumReview(user_id=user.id, spotify_album_id="alb1", album_name="D", artist_name="B",
                           is_private=privada, created_at=datetime(2026, 1, dia))

    test_db.session.add_all([
        review(user_mock, 1), review(user_mock, 2, privada=True), review(outro, 3), review(outro, 4, privada=True),
    ])
    test_db.session.commit()

    corpo = auth_client.get("/api/albums/alb1/reviews").get_json()

    assert [r["user_id"] for r in corpo["data"]] == [str(user_mock.id)] * 2 + [str(outro.id)]
    assert corpo["meta"]["community"]["review_count"] == 2


# --- O que está tocando ---

def test_now_playing_traz_ids_sem_repetir_artista(auth_client, test_db, user_mock, mock_spotify):
    user_mock.token_expires_at = 4102444800
    test_db.session.commit()
    mock_spotify.return_value.current_user_playing_track.return_value = {
        "is_playing": True, "currently_playing_type": "track",
        "item": {
            "id": "t1", "name": "Faixa",
            "artists": [{"id": "art1", "name": "Banda"}, {"id": "art2", "name": "Convidada"}, {"id": None, "name": "?"}],
            "album": {"id": "alb1", "name": "Disco", "artists": [{"id": "art1", "name": "Banda"}],
                      "images": [], "release_date": "2020"},
        },
    }

    dados = auth_client.get("/api/me/now-playing").get_json()["data"]

    assert dados["track_id"] == "t1"
    assert dados["album"]["id"] == "alb1"
    assert dados["artists"] == [{"id": "art1", "name": "Banda"}, {"id": "art2", "name": "Convidada"}]


# --- Sugestões de platina ---

@pytest.fixture
def favoritos(test_db, user_mock, mock_spotify):
    """Três artistas favoritos, com a discografia (dois discos cada) já sincronizada."""
    user_mock.token_expires_at = 4102444800
    for a in ("a1", "a2", "a3"):
        test_db.session.add(Artist(spotify_artist_id=a, name=f"Banda {a}", image_url=f"https://img/{a}.jpg",
                                   last_synced_at=AGORA, discography_synced_at=AGORA))
        test_db.session.flush()
        for n in (1, 2):
            test_db.session.add(Album(spotify_album_id=f"{a}-d{n}", name=f"Disco {n}", clean_name=f"Disco {n}",
                                      artist_name=f"Banda {a}", artist_spotify_id=a, release_date=f"200{n}",
                                      is_canonical=True, last_synced_at=AGORA))
    test_db.session.commit()
    sp = mock_spotify.return_value
    sp.current_user_top_artists.return_value = {"items": [{"id": a, "name": f"Banda {a}"} for a in ("a1", "a2", "a3")]}
    return sp


def _avaliar(test_db, user, album_id):
    test_db.session.add(AlbumReview(user_id=user.id, spotify_album_id=album_id, album_name="D", artist_name="B"))
    test_db.session.commit()


def _sugestoes(client):
    resposta = client.get("/api/me/suggestions/platinums")
    assert resposta.status_code == 200, resposta.get_json()
    return {s["spotify_artist_id"]: s for s in resposta.get_json()["data"]}


def test_sugestao_traz_artista_e_quanto_falta(auth_client, test_db, user_mock, favoritos):
    _avaliar(test_db, user_mock, "a1-d1")

    sugestao = _sugestoes(auth_client)["a1"]

    assert {k: v for k, v in sugestao.items() if k != "suggested_albums"} == {
        "spotify_artist_id": "a1", "artist_name": "Banda a1", "artist_image_url": "https://img/a1.jpg",
        "total_required": 2, "completed_count": 1, "percentage": 50,
    }
    assert [d["spotify_album_id"] for d in sugestao["suggested_albums"]] == ["a1-d2"]


def test_disco_avaliado_sai_na_hora_sem_voltar_ao_spotify(auth_client, test_db, user_mock, favoritos):
    assert set(_sugestoes(auth_client)) == {"a1", "a2", "a3"}

    _avaliar(test_db, user_mock, "a1-d1")
    assert [d["spotify_album_id"] for d in _sugestoes(auth_client)["a1"]["suggested_albums"]] == ["a1-d2"]

    _avaliar(test_db, user_mock, "a1-d2")
    assert set(_sugestoes(auth_client)) == {"a2", "a3"}

    favoritos.current_user_top_artists.assert_called_once()
    favoritos.artist_albums.assert_not_called()
    favoritos.artist.assert_not_called()


def test_falha_em_um_artista_nao_derruba_os_outros(auth_client, test_db, favoritos):
    Artist.query.filter_by(spotify_artist_id="a2").update({"discography_synced_at": None})
    test_db.session.commit()
    favoritos.artist_albums.side_effect = RuntimeError("caiu")

    assert set(_sugestoes(auth_client)) == {"a1", "a3"}


def test_se_todos_falham_e_erro_e_nao_lista_vazia(auth_client, favoritos, monkeypatch):
    def falhar(user, artist_id):
        raise SpotifyAPIError("Spotify fora do ar")

    monkeypatch.setattr(ArtistService, "get_platinum_progress", falhar)

    assert auth_client.get("/api/me/suggestions/platinums").status_code == 502


def test_tudo_platinado_devolve_lista_vazia(auth_client, test_db, user_mock, favoritos):
    for a in ("a1", "a2", "a3"):
        for n in (1, 2):
            _avaliar(test_db, user_mock, f"{a}-d{n}")

    assert _sugestoes(auth_client) == {}
    assert UserPlatinum.query.count() == 3


def test_sugestoes_exigem_login(client, test_db):
    assert client.get("/api/me/suggestions/platinums").status_code == 401
