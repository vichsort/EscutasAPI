from pathlib import Path

import pytest
from flask_jwt_extended import create_access_token

from app.extensions import cache, limiter
from app.models.user import User

FRONT_SRC = Path(__file__).resolve().parents[3] / "Escutas" / "src"

ARTISTA = {
    "id": "art1",
    "name": "Banda",
    "images": [{"url": "https://img/artista.jpg"}],
    "genres": ["rock"],
}

def album_resumido(album_id="alb1", nome="Disco"):
    return {
        "id": album_id,
        "name": nome,
        "album_type": "album",
        "artists": [{"id": "art1", "name": "Banda"}],
        "images": [{"url": "https://img/capa.jpg"}],
        "release_date": "2020-05-01",
    }


def album_completo(album_id="alb1", nome="Disco"):
    return {
        **album_resumido(album_id, nome),
        "total_tracks": 2,
        "tracks": {
            "items": [
                {"id": "t1", "name": "Faixa 1", "disc_number": 1, "track_number": 1, "duration_ms": 180000},
                {"id": "t2", "name": "Faixa 2", "disc_number": 1, "track_number": 2, "duration_ms": 200000},
            ],
            "next": None,
        },
    }


ALBUM_RESUMIDO = album_resumido()
ALBUM_COMPLETO = album_completo()

FAIXA = {"id": "t1", "name": "Faixa 1", "artists": ALBUM_RESUMIDO["artists"], "album": ALBUM_RESUMIDO}


@pytest.fixture(scope="session")
def front_src():
    if not FRONT_SRC.is_dir():
        pytest.skip(f"repositório do front não encontrado em {FRONT_SRC}")
    return FRONT_SRC


@pytest.fixture(autouse=True)
def sem_estado_compartilhado(app):
    """O cache e os contadores do limiter persistem entre testes do mesmo processo."""
    cache.clear()
    limiter.enabled = False
    yield
    limiter.enabled = True
    cache.clear()


@pytest.fixture(autouse=True)
def spotify(mock_spotify):
    """Respostas no formato real do Spotify; todo o resto do caminho é código da API."""
    sp = mock_spotify.return_value
    sp.artist.return_value = ARTISTA
    sp.album.return_value = ALBUM_COMPLETO
    sp.search.return_value = {
        "artists": {"items": [ARTISTA]},
        "albums": {"items": [ALBUM_RESUMIDO]},
        "tracks": {"items": [FAIXA]},
    }
    sp.current_user_playing_track.return_value = {
        "is_playing": True,
        "currently_playing_type": "track",
        "item": FAIXA,
    }
    sp.current_user_recently_played.return_value = {
        "items": [{"context": {"type": "album"}, "track": FAIXA}] * 3
    }
    sp.album_tracks.return_value = {"items": [{"uri": "spotify:track:t1"}]}
    sp.current_user_playlist_create.return_value = {"id": "playlist1"}
    definir_discografia(sp, {"alb1": "Disco"})
    return sp


def definir_discografia(sp, albuns):
    """Discografia de estúdio de `art1` no Spotify: {id: nome}."""
    sp.artist_albums.return_value = {
        "items": [album_resumido(id_, nome) for id_, nome in albuns.items()],
        "next": None,
    }
    sp.albums.side_effect = lambda ids: {"albums": [album_completo(id_, albuns[id_]) for id_ in ids]}


@pytest.fixture
def api(auth_client, user_mock, test_db):
    """Cliente autenticado, com token do Spotify válido e perfil completo."""
    user_mock.token_expires_at = 4102444800  # 01/01/2100: não tenta renovar
    user_mock.avatar_url = "https://img/avatar.jpg"
    test_db.session.commit()
    return auth_client


@pytest.fixture
def outro_usuario(test_db):
    usuario = User(
        spotify_id="outro",
        display_name="Outro",
        access_token="t",
        refresh_token="r",
        token_expires_at=4102444800,
    )
    test_db.session.add(usuario)
    test_db.session.commit()
    return usuario


@pytest.fixture
def como_outro(outro_usuario):
    """Headers que fazem a requisição como outro usuário."""
    return {"Authorization": f"Bearer {create_access_token(identity=str(outro_usuario.id))}"}


@pytest.fixture
def criar_review(api):
    """Publica uma review com o mesmo payload de useReviewDraft.js (submitReview)."""

    def _criar(album_id="alb1", nome="Disco", nota=8.0, headers=None, **extra):
        payload = {
            "album": {
                "id": album_id,
                "name": nome,
                "artist": "Banda",
                "cover_url": "https://img/capa.jpg",
                "artist_id": "art1",
            },
            "tracks": [
                {"id": "t1", "name": "Faixa 1", "track_number": 1, "userScore": nota, "is_ignored": False},
                {"id": "t2", "name": "Faixa 2", "track_number": 2, "userScore": nota, "is_ignored": False},
            ],
            "review_text": "Bom demais",
            "is_private": False,
            **extra,
        }
        resposta = api.post("/api/reviews", json=payload, headers=headers)
        assert resposta.status_code == 201, resposta.get_json()
        return resposta.get_json()["data"]

    return _criar
