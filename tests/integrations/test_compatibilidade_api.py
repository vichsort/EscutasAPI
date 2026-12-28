"""Percentual de compatibilidade e "o que nos une", no perfil de outra pessoa."""
import uuid
from datetime import datetime, timedelta

import pytest
from flask_jwt_extended import create_access_token

from app.models import Album, AlbumReview, Artist, User

INICIO = datetime(2026, 1, 1, 12)


@pytest.fixture
def bia(test_db, user_mock):
    pessoa = User(spotify_id="bia", display_name="Bia")
    test_db.session.add(pessoa)
    test_db.session.commit()
    return pessoa


@pytest.fixture
def avaliar(test_db):
    def _avaliar(pessoa, album_id, nota, dia=0, **extra):
        review = AlbumReview(user_id=pessoa.id, spotify_album_id=album_id, album_name=f"Disco {album_id}",
                             artist_name="Banda", cover_url="https://img/capa.jpg", average_score=nota,
                             created_at=INICIO + timedelta(days=dia), **extra)
        test_db.session.add(review)
        test_db.session.commit()
        return review
    return _avaliar


@pytest.fixture
def cadastrar(test_db):
    """Cria a linha do álbum, como a sincronização com o Spotify."""
    def _cadastrar(album_id, clean_name, artista="art1", canonico=True):
        if not Artist.query.filter_by(spotify_artist_id=artista).first():
            test_db.session.add(Artist(spotify_artist_id=artista, name=artista))
            test_db.session.flush()
        test_db.session.add(Album(spotify_album_id=album_id, name=album_id, clean_name=clean_name,
                                  artist_name=artista, artist_spotify_id=artista, is_canonical=canonico))
        test_db.session.commit()
    return _cadastrar


@pytest.fixture
def ler(auth_client):
    def _ler(alvo, como=None):
        headers = {"Authorization": f"Bearer {create_access_token(identity=str(como.id))}"} if como else None
        resposta = auth_client.get(f"/api/users/{alvo}/compatibility", headers=headers)
        assert resposta.status_code == 200, resposta.get_json()
        return resposta.get_json()["data"]
    return _ler


def test_percentual_pela_diferenca_media(ler, avaliar, user_mock, bia):
    for album, minha, dela in [("a", 9.0, 9.0), ("b", 8.0, 6.0)]:
        avaliar(user_mock, album, minha)
        avaliar(bia, album, dela)

    dados = ler(bia.id)

    assert (dados["percentage"], dados["common_albums"]) == (75, 2)


def test_notas_iguais_dao_100(ler, avaliar, user_mock, bia):
    avaliar(user_mock, "a", 0.0)
    dela = avaliar(bia, "a", 0.0)

    assert ler(bia.id) == {
        "percentage": 100,
        "common_albums": 1,
        "closest": {
            "review_id": str(dela.id), "album_name": "Disco a", "cover_url": "https://img/capa.jpg",
            "my_score": 0.0, "their_score": 0.0,
        },
    }


def test_diferenca_de_4_ou_mais_da_0(ler, avaliar, user_mock, bia):
    avaliar(user_mock, "a", 10.0)
    avaliar(bia, "a", 3.0)

    assert ler(bia.id) == {"percentage": 0, "common_albums": 1, "closest": None}


@pytest.mark.parametrize("dela, une", [(8.2, True), (8.1, False)])
def test_limite_de_um_ponto(ler, avaliar, user_mock, bia, dela, une):
    # 9.2 - 8.2 passa de 1 em ponto flutuante
    avaliar(user_mock, "a", 9.2)
    avaliar(bia, "a", dela)

    assert (ler(bia.id)["closest"] is not None) is une


def test_une_o_album_de_menor_diferenca(ler, avaliar, user_mock, bia):
    for album, minha, dela in [("a", 10.0, 9.5), ("b", 5.0, 5.1)]:
        avaliar(user_mock, album, minha)
        avaliar(bia, album, dela)

    assert ler(bia.id)["closest"]["album_name"] == "Disco b"


def test_empate_fica_com_a_maior_soma(ler, avaliar, user_mock, bia):
    for dia, (album, nota) in enumerate([("a", 9.0), ("b", 6.0)]):
        avaliar(user_mock, album, nota, dia)
        avaliar(bia, album, nota, dia)

    assert ler(bia.id)["closest"]["album_name"] == "Disco a"


@pytest.mark.parametrize("dia_a, dia_b, esperado", [(1, 2, "Disco b"), (2, 1, "Disco a")])
def test_segundo_empate_fica_com_a_review_mais_recente_dela(
    ler, avaliar, user_mock, bia, dia_a, dia_b, esperado
):
    for album, dia in [("a", dia_a), ("b", dia_b)]:
        avaliar(user_mock, album, 9.0)
        avaliar(bia, album, 9.0, dia)

    assert ler(bia.id)["closest"]["album_name"] == esperado


@pytest.mark.parametrize("minha_privada, dela_privada", [(True, False), (False, True)])
def test_privadas_ficam_de_fora(ler, avaliar, user_mock, bia, minha_privada, dela_privada):
    avaliar(user_mock, "a", 9.0, is_private=minha_privada)
    avaliar(bia, "a", 9.0, is_private=dela_privada)

    assert ler(bia.id) is None


def test_privada_recente_nao_esconde_a_publica_antiga(ler, avaliar, user_mock, bia):
    avaliar(user_mock, "a", 9.0)
    avaliar(bia, "a", 9.0, dia=0)
    avaliar(bia, "a", 2.0, dia=5, is_private=True)

    assert ler(bia.id)["percentage"] == 100


def test_vale_a_review_mais_recente(ler, avaliar, user_mock, bia):
    avaliar(user_mock, "a", 2.0, dia=0)
    avaliar(user_mock, "a", 9.0, dia=5)
    avaliar(bia, "a", 9.0)

    dados = ler(bia.id)

    assert (dados["percentage"], dados["common_albums"]) == (100, 1)


def test_deluxe_e_normal_sao_o_mesmo_album(ler, avaliar, cadastrar, user_mock, bia):
    cadastrar("normal", "X")
    cadastrar("deluxe", "X")
    avaliar(user_mock, "deluxe", 9.0)
    avaliar(bia, "normal", 9.0)

    assert ler(bia.id)["common_albums"] == 1


def test_mais_recente_vale_entre_edicoes(ler, avaliar, cadastrar, user_mock, bia):
    cadastrar("normal", "X")
    cadastrar("deluxe", "X")
    avaliar(user_mock, "normal", 2.0, dia=0)
    avaliar(user_mock, "deluxe", 9.0, dia=5)
    avaliar(bia, "normal", 9.0)

    dados = ler(bia.id)

    assert (dados["percentage"], dados["common_albums"]) == (100, 1)


def test_nao_canonico_so_casa_pelo_id(ler, avaliar, cadastrar, user_mock, bia):
    cadastrar("estudio", "X")
    cadastrar("ao-vivo", "X", canonico=False)
    avaliar(user_mock, "ao-vivo", 9.0)
    avaliar(bia, "estudio", 9.0)
    assert ler(bia.id) is None

    avaliar(bia, "ao-vivo", 9.0)

    assert ler(bia.id)["common_albums"] == 1


def test_mesmo_nome_de_artistas_diferentes(ler, avaliar, cadastrar, user_mock, bia):
    cadastrar("a", "Greatest", artista="art1")
    cadastrar("b", "Greatest", artista="art2")
    avaliar(user_mock, "a", 9.0)
    avaliar(bia, "b", 9.0)

    assert ler(bia.id) is None


def test_album_sem_linha_no_banco(ler, avaliar, user_mock, bia):
    album = f"custom:{uuid.uuid4()}"
    avaliar(user_mock, album, 9.0)
    avaliar(bia, album, 8.0)
    avaliar(bia, f"custom:{uuid.uuid4()}", 8.0)

    dados = ler(bia.id)

    assert (dados["percentage"], dados["common_albums"]) == (75, 1)


def test_os_dois_veem_o_mesmo_percentual(ler, avaliar, user_mock, bia):
    avaliar(user_mock, "a", 9.0)
    avaliar(bia, "a", 8.5)

    meu, dela = ler(bia.id), ler(user_mock.id, como=bia)

    assert meu["percentage"] == dela["percentage"]
    assert (meu["closest"]["my_score"], meu["closest"]["their_score"]) == (9.0, 8.5)
    assert (dela["closest"]["my_score"], dela["closest"]["their_score"]) == (8.5, 9.0)


def test_sem_album_em_comum(ler, avaliar, user_mock, bia):
    avaliar(user_mock, "a", 9.0)
    avaliar(bia, "b", 9.0)

    assert ler(bia.id) is None


@pytest.mark.parametrize("por_me", [True, False])
def test_proprio_perfil(ler, avaliar, user_mock, por_me):
    avaliar(user_mock, "a", 9.0)

    assert ler("me" if por_me else user_mock.id) is None


def test_usuario_inexistente(auth_client):
    resposta = auth_client.get(f"/api/users/{uuid.uuid4()}/compatibility")

    assert resposta.status_code == 404
    assert "Usuário" in resposta.get_json()["message"]  # e não a mensagem de rota inexistente


def test_exige_login(client, user_mock):
    assert client.get(f"/api/users/{user_mock.id}/compatibility").status_code == 401
