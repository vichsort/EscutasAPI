import pytest

from app.models import CustomAlbum
from app.services import SpotifyService

def test_criar_custom_album_sucesso(auth_client):
    """Caminho feliz — cria álbum com tracks."""
    payload = {
        "name": "Álbum da Garagem",
        "artist_name": "Banda Caseira",
        "cover_url": "https://exemplo.com/capa.jpg",
        "tracks": [
            {"name": "Abertura", "track_number": 1, "duration_ms": 120000},
            {"name": "Encerramento", "track_number": 2, "duration_ms": 180000}
        ]
    }

    response = auth_client.post('/api/albums/custom', json=payload)

    assert response.status_code == 201
    data = response.get_json()['data']
    assert data['name'] == "Álbum da Garagem"
    assert data['spotify_album_id'].startswith("custom:")
    assert len(data['tracks']) == 2

def test_criar_custom_album_sem_tracks(auth_client):
    """Álbum precisa de ao menos uma faixa: sem nenhuma, não dá para avaliar."""
    payload = {
        "name": "Álbum Minimalista",
        "artist_name": "Artista Zen"
    }

    response = auth_client.post('/api/albums/custom', json=payload)

    assert response.status_code == 400

def test_criar_custom_album_cover_url_invalida(auth_client):
    """URL de capa inválida deve ser barrada pelo Pydantic."""
    payload = {
        "name": "Álbum Suspeito",
        "artist_name": "Hacker",
        "cover_url": "javascript:alert(1)"
    }

    response = auth_client.post('/api/albums/custom', json=payload)
    assert response.status_code == 400

def test_criar_custom_album_sem_autenticacao(client):
    """Sem JWT deve retornar 401."""
    payload = {
        "name": "Álbum Anônimo",
        "artist_name": "Sem Usuário"
    }

    response = client.post('/api/albums/custom', json=payload)
    assert response.status_code == 401

def test_criar_custom_album_nome_ausente(auth_client):
    """Payload sem nome deve ser barrado."""
    payload = {
        "artist_name": "Artista Sem Nome"
    }

    response = auth_client.post('/api/albums/custom', json=payload)
    assert response.status_code == 400


# --- Validação: cada caso parte de um payload válido e estraga um campo só ---

def _payload(**extra):
    return {
        "name": "Demo", "artist_name": "Garagem", "cover_url": None,
        "tracks": [{"name": "Um", "track_number": 1}, {"name": "Dois", "track_number": 2}],
        **extra,
    }


def _faixa(**extra):
    return [{"name": "Um", "track_number": 1, **extra}]


def test_payload_base_e_valido(auth_client):
    assert auth_client.post('/api/albums/custom', json=_payload()).status_code == 201


@pytest.mark.parametrize("campo", [
    {"tracks": []},
    {"tracks": None},
    {"name": "   "},
    {"name": "a" * 256},
    {"artist_name": ""},
    {"artist_name": "a" * 201},
    {"cover_url": "javascript:alert(1)"},
    {"cover_url": "https://x.com/" + "a" * 500},
    {"tracks": _faixa(name="  ")},
    {"tracks": _faixa(name="a" * 256)},
    {"tracks": _faixa(track_number=0)},
    {"tracks": _faixa(track_number=10 ** 10)},
    {"tracks": _faixa(duration_ms=-1)},
    {"tracks": _faixa(duration_ms=10 ** 10)},
    {"tracks": _faixa() * 2},
], ids=str)
def test_campo_invalido_da_400_e_nao_grava(auth_client, campo):
    resposta = auth_client.post('/api/albums/custom', json=_payload(**campo))

    assert resposta.status_code == 400
    assert CustomAlbum.query.count() == 0


def test_textos_sao_gravados_sem_espacos_nas_pontas(auth_client):
    dados = auth_client.post('/api/albums/custom', json=_payload(
        name="  Demo ", artist_name=" Garagem ", cover_url="  ", tracks=_faixa(name=" Um ")
    )).get_json()["data"]

    assert (dados["name"], dados["artist_name"], dados["cover_url"], dados["tracks"][0]["name"]) == (
        "Demo", "Garagem", None, "Um")


# --- De ponta a ponta: criar, abrir, avaliar e reabrir, sem o Spotify ---

@pytest.mark.parametrize("nome", ["Demo", "a" * 255])
def test_criar_avaliar_e_reabrir_nao_fala_com_o_spotify(auth_client, user_mock, test_db, mock_spotify, monkeypatch, nome):
    def proibido(*args, **kwargs):
        raise AssertionError("falou com o Spotify")
    for metodo in ("get_client", "get_client_by_user_id"):
        monkeypatch.setattr(SpotifyService, metodo, proibido)
    user_mock.token_expires_at = 4102444800  # 01/01/2100: criar a review renovaria um token vencido
    test_db.session.commit()

    criado = auth_client.post('/api/albums/custom', json=_payload(name=nome, tracks=[
        {"name": "Dois", "track_number": 2, "duration_ms": 60000}, {"name": nome, "track_number": 1},
    ])).get_json()["data"]
    album_id = criado["spotify_album_id"]

    album = auth_client.get(f'/api/albums/{album_id}').get_json()["data"]
    assert [t["name"] for t in album["tracks"]] == [nome, "Dois"]

    # Mesmo payload de useReviewDraft.js, montado com o álbum que a API devolveu
    resposta = auth_client.post('/api/reviews', json={
        "album": {"id": album["id"], "name": album["name"], "artist": album["artist"],
                  "cover_url": album["cover_url"], "artist_id": album["spotify_artist_id"]},
        "tracks": [{"id": t["id"], "name": t["name"], "track_number": t["track_number"],
                    "userScore": 8.0, "is_ignored": False} for t in album["tracks"]],
        "review_text": "", "is_private": False, "rating_mode": "numeric",
    })
    assert resposta.status_code == 201, resposta.get_json()
    review_id = resposta.get_json()["data"]["id"]

    review = auth_client.get(f'/api/reviews/{review_id}').get_json()["data"]
    assert review["spotify_album_id"] == album_id
    assert [t["track_name"] for t in review["tracks"]] == [nome, "Dois"]

    pagina = auth_client.get(f'/api/albums/{album_id}/reviews').get_json()
    assert [r["id"] for r in pagina["data"]] == [review_id]
    assert pagina["meta"]["album"]["name"] == nome
