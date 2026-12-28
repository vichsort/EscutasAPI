"""Voto de curadoria: situação do álbum, troca e retirada, e as medalhas de todos na hora."""
from datetime import datetime, timezone

import pytest
from flask_jwt_extended import create_access_token
from sqlalchemy import event

from app.extensions import cache, limiter
from app.models import Album, AlbumCurationVote, AlbumReview, Artist, User, UserPlatinum
from app.services.artist_service import ArtistService

ANTIGA = datetime(2024, 1, 1)


@pytest.fixture(autouse=True)
def sem_estado_compartilhado(app):
    cache.clear()
    limiter.enabled = False
    yield
    limiter.enabled = True
    cache.clear()


@pytest.fixture
def discos(test_db):
    """Dois discos que contam, uma edição deluxe do primeiro e uma coletânea, que não contam."""
    def _discos(artista="art1", prefixo="", sincronizada=True):
        agora = datetime.now(timezone.utc)
        test_db.session.add(Artist(spotify_artist_id=artista, name="Banda", image_url="https://img/a.jpg",
                                   last_synced_at=agora, discography_synced_at=agora if sincronizada else None))
        test_db.session.flush()
        for album_id, nome, conta in (
            ("um", "Um", True), ("um_deluxe", "Um", False), ("dois", "Dois", True), ("hits", "Hits", False)
        ):
            test_db.session.add(Album(
                spotify_album_id=prefixo + album_id, name=nome, clean_name=nome, artist_name="Banda",
                artist_spotify_id=artista, release_date="2020-01-01", total_tracks=0, is_canonical=conta,
                last_synced_at=agora,
            ))
        test_db.session.commit()
    return _discos


@pytest.fixture
def pessoa(test_db):
    def _pessoa(nome, albuns=(), medalha=False):
        user = User(spotify_id=nome, display_name=nome, access_token="t", refresh_token="r",
                    token_expires_at=4102444800)
        test_db.session.add(user)
        test_db.session.flush()
        for album_id in albuns:
            test_db.session.add(AlbumReview(user_id=user.id, spotify_album_id=album_id, album_name="X",
                                            artist_name="Banda", is_private=True))
        if medalha:
            test_db.session.add(UserPlatinum(user_id=user.id, spotify_artist_id="art1", artist_name="Banda",
                                             achieved_at=ANTIGA))
        test_db.session.commit()
        return user
    return _pessoa


def _votar(client, album_id, conta, user=None, status=200):
    headers = {"Authorization": f"Bearer {create_access_token(identity=str(user.id))}"} if user else None
    url = f"/api/albums/{album_id}/curate"
    resposta = client.delete(url, headers=headers) if conta is None \
        else client.post(url, json={"is_canonical": conta}, headers=headers)
    assert resposta.status_code == status, resposta.get_json()
    return resposta.get_json().get("data")


def _medalhas():
    return {
        nome: data for nome, data in
        User.query.join(UserPlatinum, UserPlatinum.user_id == User.id)
        .with_entities(User.spotify_id, UserPlatinum.achieved_at)
    }


def test_votar_trocar_e_retirar(auth_client, user_mock, test_db, discos, pessoa, um_voto_decide):
    discos()
    user_mock.token_expires_at = 4102444800
    test_db.session.commit()

    def situacao():
        album = auth_client.get("/api/albums/dois").get_json()["data"]
        assert album["is_canonical"] == album["curation"]["is_canonical"]
        return album["curation"]

    base = {"is_canonical": True, "counts_for_platinum": True, "my_vote": None, "votes_for": 0, "votes_against": 0}
    assert situacao() == base

    fora = {**base, "is_canonical": False, "counts_for_platinum": False, "my_vote": False, "votes_against": 1}
    assert _votar(auth_client, "dois", False) == fora
    assert _votar(auth_client, "dois", False) == fora
    assert situacao() == fora

    # Empate: vale a classificação automática
    outra = pessoa("outra")
    assert _votar(auth_client, "dois", True, outra) == {
        **base, "my_vote": True, "votes_for": 1, "votes_against": 1
    }
    assert situacao()["my_vote"] is False

    assert _votar(auth_client, "dois", True)["votes_for"] == 2
    _votar(auth_client, "dois", None, outra)
    assert _votar(auth_client, "dois", None) == base
    assert _votar(auth_client, "dois", None) == base
    assert AlbumCurationVote.query.count() == 0


def test_um_voto_so_nao_muda_a_platina_e_dois_iguais_mudam(auth_client, discos, pessoa):
    discos()
    pessoa("so_um", ["um"])
    outra = pessoa("outra")

    assert _votar(auth_client, "dois", False)["is_canonical"] is True
    assert _medalhas() == {}
    assert _votar(auth_client, "dois", False, outra)["is_canonical"] is False
    assert set(_medalhas()) == {"so_um"}
    assert _votar(auth_client, "dois", True, outra)["is_canonical"] is True
    assert _medalhas() == {}


def test_edicao_que_nao_conta_mostra_que_o_disco_conta(auth_client, discos):
    discos()

    situacao = _votar(auth_client, "um_deluxe", False)

    assert (situacao["is_canonical"], situacao["counts_for_platinum"]) == (False, True)


@pytest.mark.parametrize("album_id, status", [("nao_existe", 404), ("custom:123", 400)])
def test_so_vota_em_album_que_existe_e_nao_e_customizado(auth_client, test_db, album_id, status):
    _votar(auth_client, album_id, True, status=status)
    _votar(auth_client, album_id, None, status=status)
    assert AlbumCurationVote.query.count() == 0


def test_voto_exige_login(client, discos):
    discos()
    assert client.post("/api/albums/um/curate", json={"is_canonical": True}).status_code == 401
    assert client.delete("/api/albums/um/curate").status_code == 401


def test_medalhas_de_todos_mudam_na_hora_e_a_data_de_quem_fica_nao(auth_client, mock_spotify, discos, pessoa, um_voto_decide):
    discos()
    pessoa("completa", ["um_deluxe", "dois"], medalha=True)
    pessoa("so_um", ["um"])
    pessoa("nada")

    _votar(auth_client, "dois", False)
    medalhas = _medalhas()
    assert set(medalhas) == {"completa", "so_um"}
    assert medalhas["completa"] == ANTIGA
    assert UserPlatinum.query.filter(UserPlatinum.achieved_at != ANTIGA).one().artist_image_url == "https://img/a.jpg"

    _votar(auth_client, "dois", None)
    assert _medalhas() == {"completa": ANTIGA}

    # Um disco a mais na conta tira a medalha de quem não o avaliou
    _votar(auth_client, "hits", True)
    assert _medalhas() == {}

    mock_spotify.assert_not_called()


def test_sem_nenhum_disco_contando_ninguem_tem_medalha(auth_client, discos, pessoa, um_voto_decide):
    discos()
    pessoa("completa", ["um", "dois"], medalha=True)

    _votar(auth_client, "um", False)
    _votar(auth_client, "dois", False)

    assert _medalhas() == {}


def test_outro_artista_e_discografia_nao_sincronizada_nao_mudam(auth_client, discos, pessoa, um_voto_decide):
    discos(sincronizada=False)
    discos("art2", "b_")
    pessoa("antiga", medalha=True)

    _votar(auth_client, "dois", False)
    _votar(auth_client, "b_dois", False)

    assert _medalhas() == {"antiga": ANTIGA}


def test_falha_nas_medalhas_nao_perde_o_voto(auth_client, discos, monkeypatch):
    discos()

    def falhar(*args):
        raise RuntimeError("falhou")
    monkeypatch.setattr(ArtistService, "refresh_artist_medals", falhar)

    assert _votar(auth_client, "dois", False)["my_vote"] is False
    assert AlbumCurationVote.query.one().is_canonical is False


def test_mesmo_numero_de_consultas_com_mais_gente(auth_client, test_db, discos, pessoa, um_voto_decide):
    discos()

    def contar(conta):
        consultas = []

        def anotar(conn, cursor, statement, *args):
            consultas.append(statement)
        event.listen(test_db.engine, "before_cursor_execute", anotar)
        try:
            _votar(auth_client, "dois", conta)
        finally:
            event.remove(test_db.engine, "before_cursor_execute", anotar)
        return len(consultas)

    pessoa("p0", ["um"])
    com_uma = contar(False)
    _votar(auth_client, "dois", True)
    for i in range(1, 6):
        pessoa(f"p{i}", ["um"])

    assert contar(False) == com_uma
    assert len(_medalhas()) == 6
