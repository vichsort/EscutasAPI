"""X1 de notas: os álbuns sorteados entre os que duas pessoas avaliaram."""
import uuid

import pytest

from app.constants import DUEL_MAX_ROUNDS
from app.models import Album, AlbumReview, Artist, User


@pytest.fixture
def bia(test_db, user_mock):
    pessoa = User(spotify_id="bia", display_name="Bia")
    test_db.session.add(pessoa)
    test_db.session.commit()
    return pessoa


@pytest.fixture
def avaliar(test_db):
    def _avaliar(pessoa, album_id, nota, **extra):
        dados = {"album_name": f"Disco {album_id}", "artist_name": "Banda", "cover_url": "https://img/capa.jpg"}
        test_db.session.add(AlbumReview(user_id=pessoa.id, spotify_album_id=album_id, average_score=nota,
                                        **{**dados, **extra}))
        test_db.session.commit()
    return _avaliar


@pytest.fixture
def ler(auth_client):
    def _ler(alvo):
        resposta = auth_client.get(f"/api/users/{alvo}/score-duel")
        assert resposta.status_code == 200, resposta.get_json()
        return resposta.get_json()["data"]
    return _ler


def test_rodada_traz_o_album_de_quem_joga_e_as_duas_notas(ler, avaliar, user_mock, bia):
    avaliar(user_mock, "a", 0.0, album_name="Meu nome")
    avaliar(bia, "a", 9.1, album_name="Nome dela")

    assert ler(bia.id) == [{
        "album_name": "Meu nome", "artist_name": "Banda", "cover_url": "https://img/capa.jpg",
        "my_score": 0.0, "their_score": 9.1,
    }]


def test_notas_saem_com_uma_casa(ler, avaliar, user_mock, bia):
    # Senão a tela mostraria 8.0 e 8.0 e diria que uma é maior
    avaliar(user_mock, "a", 8.01)
    avaliar(bia, "a", 8.0)

    rodada = ler(bia.id)[0]

    assert (rodada["my_score"], rodada["their_score"]) == (8.0, 8.0)


def test_com_poucos_albuns_entram_todos(ler, avaliar, user_mock, bia):
    for album in "abc":
        avaliar(user_mock, album, 8.0)
        avaliar(bia, album, 7.0)

    assert {rodada["album_name"] for rodada in ler(bia.id)} == {"Disco a", "Disco b", "Disco c"}


def test_sorteia_ate_o_limite_sem_repetir(ler, avaliar, user_mock, bia):
    for i in range(DUEL_MAX_ROUNDS + 5):
        avaliar(user_mock, f"alb{i}", 8.0)
        avaliar(bia, f"alb{i}", 7.0)

    partidas = [[rodada["album_name"] for rodada in ler(bia.id)] for _ in range(5)]

    assert all(len(partida) == len(set(partida)) == DUEL_MAX_ROUNDS for partida in partidas)
    assert any(partida != partidas[0] for partida in partidas)


@pytest.mark.parametrize("minha_privada, dela_privada", [(True, False), (False, True)])
def test_privadas_ficam_de_fora(ler, avaliar, user_mock, bia, minha_privada, dela_privada):
    avaliar(user_mock, "a", 9.0, is_private=minha_privada)
    avaliar(bia, "a", 9.0, is_private=dela_privada)

    assert ler(bia.id) == []


def test_deluxe_e_normal_sao_uma_rodada_so(ler, avaliar, test_db, user_mock, bia):
    test_db.session.add(Artist(spotify_artist_id="art1", name="Banda"))
    test_db.session.flush()
    for album_id in ("normal", "deluxe"):
        test_db.session.add(Album(spotify_album_id=album_id, name=album_id, clean_name="X", artist_name="Banda",
                                  artist_spotify_id="art1", is_canonical=True))
    test_db.session.commit()
    avaliar(user_mock, "deluxe", 9.0)
    avaliar(bia, "normal", 8.0)

    assert len(ler(bia.id)) == 1


def test_sem_album_em_comum(ler, avaliar, user_mock, bia):
    avaliar(user_mock, "a", 9.0)
    avaliar(bia, "b", 9.0)

    assert ler(bia.id) == []


@pytest.mark.parametrize("por_me", [True, False])
def test_proprio_perfil(ler, avaliar, user_mock, por_me):
    avaliar(user_mock, "a", 9.0)

    assert ler("me" if por_me else user_mock.id) == []


def test_usuario_inexistente(auth_client):
    resposta = auth_client.get(f"/api/users/{uuid.uuid4()}/score-duel")

    assert resposta.status_code == 404
    assert "Usuário" in resposta.get_json()["message"]


def test_exige_login(client, user_mock):
    assert client.get(f"/api/users/{user_mock.id}/score-duel").status_code == 401
