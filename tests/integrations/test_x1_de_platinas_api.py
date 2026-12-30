"""X1 de platinas: os artistas sorteados entre os que duas pessoas começaram a platinar."""
import uuid
from datetime import datetime, timezone

import pytest

from app.constants import DUEL_MAX_ROUNDS
from app.models import Album, AlbumCurationVote, AlbumReview, Artist, User


@pytest.fixture
def bia(test_db, user_mock):
    pessoa = User(spotify_id="bia", display_name="Bia")
    test_db.session.add(pessoa)
    test_db.session.commit()
    return pessoa


@pytest.fixture
def artista(test_db):
    def _artista(artist_id, discos, sincronizada=True):
        """`discos`: ids dos álbuns canônicos. O título é o próprio id."""
        test_db.session.add(Artist(
            spotify_artist_id=artist_id, name=f"Artista {artist_id}", image_url="https://img/foto.jpg",
            discography_synced_at=datetime.now(timezone.utc) if sincronizada else None
        ))
        test_db.session.flush()
        for album_id in discos:
            test_db.session.add(album(album_id, artist_id))
        test_db.session.commit()
    return _artista


def album(album_id, artist_id, **extra):
    return Album(**{"spotify_album_id": album_id, "name": album_id, "clean_name": album_id, "artist_name": "Banda",
                    "artist_spotify_id": artist_id, "is_canonical": True, **extra})


@pytest.fixture
def avaliar(test_db):
    def _avaliar(pessoa, *album_ids, privada=False):
        for album_id in album_ids:
            test_db.session.add(AlbumReview(
                user_id=pessoa.id, spotify_album_id=album_id, album_name=album_id, artist_name="Banda",
                average_score=8.0, is_private=privada
            ))
        test_db.session.commit()
    return _avaliar


@pytest.fixture
def ler(auth_client):
    def _ler(alvo):
        resposta = auth_client.get(f"/api/users/{alvo}/platinum-duel")
        assert resposta.status_code == 200, resposta.get_json()
        return resposta.get_json()["data"]
    return _ler


def placar(rodada):
    return rodada["my_completed"], rodada["their_completed"], rodada["total_required"]


def test_rodada_traz_o_artista_e_os_discos_de_cada_um(ler, artista, avaliar, user_mock, bia):
    artista("x", ["a", "b", "c"])
    avaliar(user_mock, "a")
    avaliar(bia, "b", "c")  # não precisa ser o mesmo disco

    assert ler(bia.id) == [{
        "artist_name": "Artista x", "artist_image_url": "https://img/foto.jpg",
        "total_required": 3, "my_completed": 1, "their_completed": 2,
    }]


def test_os_dois_platinados(ler, artista, avaliar, user_mock, bia):
    artista("x", ["a"])
    avaliar(user_mock, "a")
    avaliar(bia, "a")

    assert placar(ler(bia.id)[0]) == (1, 1, 1)


def test_sorteia_ate_o_limite_sem_repetir(ler, artista, avaliar, user_mock, bia):
    for i in range(DUEL_MAX_ROUNDS + 5):
        artista(f"art{i}", [f"alb{i}"])
        avaliar(user_mock, f"alb{i}")
        avaliar(bia, f"alb{i}")

    partidas = [[rodada["artist_name"] for rodada in ler(bia.id)] for _ in range(5)]

    assert all(len(partida) == len(set(partida)) == DUEL_MAX_ROUNDS for partida in partidas)
    assert any(partida != partidas[0] for partida in partidas)


def test_artista_de_um_so_fica_de_fora(ler, artista, avaliar, user_mock, bia):
    artista("x", ["a"])
    artista("y", ["b"])
    avaliar(user_mock, "a")
    avaliar(bia, "b")

    assert ler(bia.id) == []


def test_privada_conta_no_valor(ler, artista, avaliar, user_mock, bia):
    artista("x", ["a", "b", "c"])
    avaliar(user_mock, "a")
    avaliar(bia, "a")
    avaliar(bia, "b", privada=True)

    assert placar(ler(bia.id)[0]) == (1, 2, 3)


@pytest.mark.parametrize("minha_privada, dela_privada", [(True, False), (False, True)])
def test_so_com_privadas_o_artista_nao_entra(ler, artista, avaliar, user_mock, bia, minha_privada, dela_privada):
    artista("x", ["a", "b"])
    avaliar(user_mock, "a", privada=minha_privada)
    avaliar(bia, "a", privada=dela_privada)

    assert ler(bia.id) == []


def test_discografia_nao_sincronizada_fica_de_fora(ler, artista, avaliar, user_mock, bia):
    artista("x", ["a"], sincronizada=False)
    avaliar(user_mock, "a")
    avaliar(bia, "a")

    assert ler(bia.id) == []


def test_disco_que_nao_conta_nao_faz_o_artista_entrar(ler, artista, avaliar, test_db, user_mock, bia):
    artista("x", ["a"])
    test_db.session.add(album("single", "x", is_canonical=False))
    test_db.session.commit()
    avaliar(user_mock, "a")
    avaliar(bia, "single")

    assert ler(bia.id) == []


def test_voto_da_comunidade_vale(ler, artista, avaliar, test_db, user_mock, bia, um_voto_decide):
    artista("x", ["a", "b"])
    test_db.session.add(album("ep", "x", is_canonical=False))
    test_db.session.add(AlbumCurationVote(user_id=bia.id, spotify_album_id="ep", is_canonical=True))
    test_db.session.add(AlbumCurationVote(user_id=bia.id, spotify_album_id="b", is_canonical=False))
    test_db.session.commit()
    avaliar(user_mock, "a", "b")
    avaliar(bia, "ep")

    assert placar(ler(bia.id)[0]) == (1, 1, 2)


def test_edicoes_contam_como_um_disco(ler, artista, avaliar, test_db, user_mock, bia):
    artista("x", ["a"])
    test_db.session.add(album("a-deluxe", "x", clean_name="a"))
    test_db.session.commit()
    avaliar(user_mock, "a", "a-deluxe")
    avaliar(bia, "a-deluxe")

    assert placar(ler(bia.id)[0]) == (1, 1, 1)


@pytest.mark.parametrize("por_me", [True, False])
def test_proprio_perfil(ler, artista, avaliar, user_mock, por_me):
    artista("x", ["a"])
    avaliar(user_mock, "a")

    assert ler("me" if por_me else user_mock.id) == []


def test_usuario_inexistente(auth_client):
    resposta = auth_client.get(f"/api/users/{uuid.uuid4()}/platinum-duel")

    assert resposta.status_code == 404
    assert "Usuário" in resposta.get_json()["message"]


def test_exige_login(client, user_mock):
    assert client.get(f"/api/users/{user_mock.id}/platinum-duel").status_code == 401
