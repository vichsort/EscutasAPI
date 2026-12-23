"""GET /api/albums/<spotify_id>/reviews: quem vê o quê, a média da comunidade e o resumo do álbum."""
from datetime import datetime

import pytest
from flask_jwt_extended import create_access_token
from spotipy.exceptions import SpotifyException
from sqlalchemy import event

from app.extensions import cache, db
from app.models import Album, AlbumReview, CustomAlbum, User

ROTA = "/api/albums/alb1/reviews"


@pytest.fixture(autouse=True)
def cache_limpo(app):
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def outro(test_db):
    usuario = User(spotify_id="outro", display_name="Outro")
    test_db.session.add(usuario)
    test_db.session.commit()
    return usuario


@pytest.fixture
def avaliar(test_db):
    def _avaliar(user, nota=8.0, album_id="alb1", dia=1, **campos):
        review = AlbumReview(**{
            "user_id": user.id, "spotify_album_id": album_id, "album_name": "Disco", "artist_name": "Banda",
            "average_score": nota, "tier": "A", "is_private": False, "created_at": datetime(2026, 1, dia), **campos,
        })
        test_db.session.add(review)
        test_db.session.commit()
        return str(review.id)
    return _avaliar


def _como(user):
    return {"Authorization": f"Bearer {create_access_token(identity=str(user.id))}"}


def _ler(client, rota=ROTA, headers=None, **query):
    resposta = client.get(rota, headers=headers, query_string=query)
    assert resposta.status_code == 200, resposta.get_json()
    return resposta.get_json()


def _ids(corpo):
    return [r["id"] for r in corpo["data"]]


def test_visitante_ve_so_as_publicas(client, user_mock, outro, avaliar):
    publica = avaliar(user_mock)
    avaliar(user_mock, nota=2.0, is_private=True)
    avaliar(outro, nota=2.0, is_private=True)

    corpo = _ler(client)

    assert _ids(corpo) == [publica]
    assert corpo["meta"]["total_items"] == 1
    assert corpo["meta"]["community"] == {"average_score": 8.0, "review_count": 1}


def test_privada_do_outro_nao_entra_em_nada(client, user_mock, outro, avaliar):
    publica = avaliar(user_mock)
    avaliar(outro, nota=2.0, is_private=True)

    corpo = _ler(client, headers=_como(user_mock))

    assert _ids(corpo) == [publica]
    assert corpo["meta"]["total_items"] == 1
    assert corpo["meta"]["community"] == {"average_score": 8.0, "review_count": 1}


def test_a_propria_privada_aparece_na_lista_mas_nao_na_media(client, user_mock, outro, avaliar):
    publica = avaliar(outro, nota=8.0)
    minha = avaliar(user_mock, nota=2.0, is_private=True)

    corpo = _ler(client, headers=_como(user_mock))

    assert _ids(corpo) == [minha, publica]
    assert corpo["meta"]["total_items"] == 2
    # A média é a mesma que os outros veem
    assert corpo["meta"]["community"] == {"average_score": 8.0, "review_count": 1}


def test_token_vencido_conta_como_visitante(client, user_mock, avaliar):
    avaliar(user_mock, is_private=True)

    corpo = _ler(client, headers={"Authorization": "Bearer invalido"})

    assert corpo["data"] == []


def test_so_reviews_do_album_pedido(client, user_mock, avaliar):
    minha = avaliar(user_mock)
    avaliar(user_mock, nota=2.0, album_id="alb2")

    corpo = _ler(client)

    assert _ids(corpo) == [minha]
    assert corpo["meta"]["community"]["average_score"] == 8.0


def test_media_com_uma_casa_como_a_de_cada_review(client, user_mock, outro, avaliar):
    for user, nota in ((user_mock, 9.5), (outro, 9.4), (outro, 9.4)):
        avaliar(user, nota=nota)

    assert _ler(client)["meta"]["community"] == {"average_score": 9.4, "review_count": 3}


def test_media_zero_nao_e_falta_de_media(client, user_mock, avaliar):
    avaliar(user_mock, nota=0.0)

    assert _ler(client)["meta"]["community"] == {"average_score": 0.0, "review_count": 1}


def test_sem_review_publica_a_media_e_nula(client, user_mock, avaliar):
    avaliar(user_mock, is_private=True)

    corpo = _ler(client, headers=_como(user_mock))

    assert corpo["meta"]["community"] == {"average_score": None, "review_count": 0}


def test_media_muda_assim_que_a_review_vira_privada(client, user_mock, outro, avaliar):
    avaliar(outro, nota=8.0)
    minha = avaliar(user_mock, nota=2.0)
    assert _ler(client)["meta"]["community"]["average_score"] == 5.0

    client.put(f"/api/reviews/{minha}", json={"is_private": True}, headers=_como(user_mock))

    assert _ler(client)["meta"]["community"] == {"average_score": 8.0, "review_count": 1}


def test_as_proprias_primeiro_depois_as_mais_recentes_sem_repetir_entre_paginas(client, user_mock, outro, avaliar):
    minha = avaliar(user_mock, dia=1)
    antiga, nova, media = (avaliar(outro, dia=dia) for dia in (2, 9, 5))
    headers = _como(user_mock)

    primeira = _ler(client, headers=headers, page=1, per_page=2)
    segunda = _ler(client, headers=headers, page=2, per_page=2)

    assert _ids(primeira) == [minha, nova]
    assert _ids(segunda) == [media, antiga]
    assert (primeira["meta"]["has_next"], segunda["meta"]["has_next"]) == (True, False)
    # A média é do álbum inteiro, não da página
    assert segunda["meta"]["community"]["review_count"] == 4


@pytest.mark.parametrize("query", [{"page": 0}, {"per_page": 101}, {"page": "x"}])
def test_paginacao_invalida_e_recusada(client, test_db, query):
    assert client.get(ROTA, query_string=query).status_code == 400


def test_busca_os_autores_junto_com_as_reviews(client, test_db, avaliar):
    pessoas = [User(spotify_id=f"u{i}", display_name=f"Pessoa {i}") for i in range(4)]
    test_db.session.add_all(pessoas)
    test_db.session.commit()
    for pessoa in pessoas:
        avaliar(pessoa)
    test_db.session.expunge_all()
    consultas = []

    def anotar(conn, cursor, statement, *args):
        consultas.append(statement)

    event.listen(db.engine, "before_cursor_execute", anotar)
    try:
        corpo = _ler(client)
    finally:
        event.remove(db.engine, "before_cursor_execute", anotar)

    assert {r["author"]["display_name"] for r in corpo["data"]} == {f"Pessoa {i}" for i in range(4)}
    assert not [c for c in consultas if "FROM users" in c]


# Resumo do álbum: o visitante não tem outra fonte, e a rota não chama o Spotify

def test_resumo_vem_do_catalogo_no_banco(client, test_db, user_mock, avaliar, mock_spotify):
    test_db.session.add(Album(spotify_album_id="alb1", name="Nome do Catálogo", artist_name="Banda",
                              cover_url="https://img/capa.jpg", release_date="2020-05-01"))
    test_db.session.commit()
    avaliar(user_mock, album_name="Nome digitado")

    assert _ler(client)["meta"]["album"] == {
        "id": "alb1", "name": "Nome do Catálogo", "artist": "Banda", "cover_url": "https://img/capa.jpg",
        "spotify_artist_id": None, "artists": [], "release_date": "2020-05-01",
    }
    mock_spotify.assert_not_called()


def test_resumo_vem_da_review_quando_o_album_nao_esta_no_banco(client, user_mock, avaliar):
    avaliar(user_mock, album_name="Disco Antigo")

    assert _ler(client)["meta"]["album"]["name"] == "Disco Antigo"


def test_resumo_nao_revela_review_privada_de_outro(client, user_mock, outro, avaliar):
    avaliar(outro, album_name="Segredo", is_private=True)

    corpo = _ler(client, headers=_como(user_mock))

    assert corpo["meta"]["album"] is None
    assert _ler(client, headers=_como(outro))["meta"]["album"]["name"] == "Segredo"


def test_album_que_ninguem_avaliou_devolve_lista_vazia(client, test_db):
    corpo = _ler(client)

    assert corpo["data"] == []
    assert corpo["meta"]["album"] is None


# Álbum customizado: não existe no Spotify

@pytest.fixture
def customizado(test_db, user_mock):
    album = CustomAlbum(user_id=user_mock.id, name="Demo", artist_name="Garagem")
    test_db.session.add(album)
    test_db.session.commit()
    return album.spotify_album_id


def test_album_customizado(client, user_mock, avaliar, customizado, mock_spotify):
    review = avaliar(user_mock, album_id=customizado)

    corpo = _ler(client, f"/api/albums/{customizado}/reviews")

    assert _ids(corpo) == [review]
    assert corpo["meta"]["album"] == {
        "id": customizado, "name": "Demo", "artist": "Garagem", "cover_url": None,
        "spotify_artist_id": None, "artists": [], "release_date": None,
    }
    mock_spotify.assert_not_called()


def test_customizado_que_so_existe_na_review(client, user_mock, avaliar):
    # POST /api/reviews sem id de álbum gera um custom: sem linha em custom_albums
    album_id = "custom:7a0c9f8e-0000-4000-8000-000000000000"
    avaliar(user_mock, album_id=album_id, album_name="Fita")

    assert _ler(client, f"/api/albums/{album_id}/reviews")["meta"]["album"]["name"] == "Fita"


@pytest.mark.parametrize("album_id", ["custom:nao-e-uuid", "custom:7a0c9f8e-0000-4000-8000-000000000000"])
def test_customizado_inexistente_da_404(client, test_db, album_id):
    resposta = client.get(f"/api/albums/{album_id}/reviews")

    assert resposta.status_code == 404
    assert "Álbum customizado" in resposta.get_json()["message"]


def test_customizado_so_com_review_privada_de_outro_da_404(client, outro, avaliar):
    album_id = "custom:7a0c9f8e-0000-4000-8000-000000000000"
    avaliar(outro, album_id=album_id, is_private=True)

    resposta = client.get(f"/api/albums/{album_id}/reviews")

    assert resposta.status_code == 404
    assert "Álbum customizado" in resposta.get_json()["message"]


@pytest.mark.parametrize("metodo", ["maybe_refresh_token", "get_client"])
def test_detalhes_do_customizado_nao_falam_com_o_spotify(auth_client, customizado, monkeypatch, metodo):
    # O usuário de teste está sem token_expires_at, ou seja, com o token vencido
    def falhar(*args, **kwargs):
        raise AssertionError("chamou o Spotify")
    monkeypatch.setattr(f"app.services.spotify_service.SpotifyService.{metodo}", falhar)

    resposta = auth_client.get(f"/api/albums/{customizado}")

    assert resposta.status_code == 200, resposta.get_json()
    assert resposta.get_json()["data"]["name"] == "Demo"


# Com a página do álbum, o link pode ser compartilhado (e digitado errado)

@pytest.mark.parametrize("status_do_spotify, esperado", [(404, 404), (400, 404), (500, 502)])
def test_detalhes_de_album_que_o_spotify_nao_conhece_dao_404(
    auth_client, user_mock, test_db, mock_spotify, status_do_spotify, esperado
):
    user_mock.token_expires_at = 4102444800
    test_db.session.commit()
    mock_spotify.return_value.album.side_effect = SpotifyException(status_do_spotify, -1, "Invalid base62 id")

    resposta = auth_client.get("/api/albums/errado")

    assert resposta.status_code == esperado
    if esperado == 404:
        assert resposta.get_json()["message"] == "Álbum não encontrado(a)."
