"""Medalha de platina ao criar e apagar review, e progresso da lista igual ao da página do artista."""
from datetime import datetime, timezone

import pytest
from sqlalchemy import event

from app.constants import CURATION_THRESHOLD
from app.models import Album, AlbumCurationVote, AlbumReview, Artist, User, UserPlatinum
from app.services.artist_service import ArtistService


@pytest.fixture
def semear(test_db):
    """Cria o artista e seus álbuns: {id: (nome limpo, canônico)}."""
    def _semear(albuns, artista="art1", sincronizada=True):
        agora = datetime.now(timezone.utc)
        test_db.session.add(Artist(spotify_artist_id=artista, name=f"Banda {artista}", genres=["rock"],
                                   image_url="https://img/a.jpg", last_synced_at=agora,
                                   discography_synced_at=agora if sincronizada else None))
        test_db.session.flush()
        for album_id, (nome, canonico) in albuns.items():
            test_db.session.add(Album(spotify_album_id=album_id, name=nome, clean_name=nome,
                                      artist_name="Banda", artist_spotify_id=artista,
                                      release_date="2020-01-01", is_canonical=canonico, last_synced_at=agora))
        test_db.session.commit()
    return _semear


def _criar(client, album_id="alb1"):
    resposta = client.post("/api/reviews", json={
        "album": {"id": album_id, "name": "Disco", "artist": "Banda", "artist_id": "art1"},
        "tracks": [{"id": "t1", "name": "Faixa", "track_number": 1, "userScore": 8.0, "is_ignored": False}],
    })
    assert resposta.status_code == 201, resposta.get_json()
    return resposta.get_json()["data"]["id"]


def _apagar(client, review_id):
    assert client.delete(f"/api/reviews/{review_id}").status_code == 200


def _medalhas():
    return [m.spotify_artist_id for m in UserPlatinum.query.all()]


def _platinas(client):
    return client.get("/api/users/me/platinums").get_json()["data"]


def _dar_medalha(test_db, user, artista="art1"):
    test_db.session.add(UserPlatinum(user_id=user.id, spotify_artist_id=artista, artist_name="Banda"))
    test_db.session.commit()


def test_medalha_acompanha_as_reviews_sem_chamar_o_spotify(auth_client, semear, mock_spotify):
    semear({"alb1": ("Um", True), "alb2": ("Dois", True)})

    _criar(auth_client, "alb1")
    assert _medalhas() == []
    segunda = _criar(auth_client, "alb2")
    assert _medalhas() == ["art1"]
    _apagar(auth_client, segunda)
    assert _medalhas() == []

    mock_spotify.assert_not_called()


def test_apagar_uma_das_reviews_do_mesmo_album_mantem_a_platina(auth_client, semear):
    semear({"alb1": ("Um", True)})
    primeira = _criar(auth_client)
    segunda = _criar(auth_client)

    _apagar(auth_client, primeira)
    assert _medalhas() == ["art1"]
    _apagar(auth_client, segunda)
    assert _medalhas() == []


def test_discografia_nao_sincronizada_nao_da_platina(auth_client, semear):
    semear({"alb1": ("Um", True)}, sincronizada=False)

    _criar(auth_client)

    assert _medalhas() == []


def test_album_fora_do_banco_ou_customizado_nao_mexe_na_medalha(auth_client, user_mock, test_db, semear):
    semear({"alb1": ("Um", True)})
    _dar_medalha(test_db, user_mock)

    for album_id in ("fora_do_banco", None):
        _apagar(auth_client, _criar(auth_client, album_id))

    assert _medalhas() == ["art1"]


def test_falha_na_medalha_nao_impede_a_review(auth_client, semear, monkeypatch):
    semear({"alb1": ("Um", True)})

    def falhar(*args):
        raise RuntimeError("falhou")
    monkeypatch.setattr(ArtistService, "_handle_platinum_medal", falhar)

    review_id = _criar(auth_client)
    assert AlbumReview.query.count() == 1
    _apagar(auth_client, review_id)
    assert AlbumReview.query.count() == 0


def test_lista_respeita_a_curadoria_da_comunidade(auth_client, user_mock, test_db, semear):
    semear({"alb1": ("Um", True), "alb2": ("Dois", True)})
    _dar_medalha(test_db, user_mock)
    for i in range(CURATION_THRESHOLD):
        eleitor = User(spotify_id=f"eleitor{i}", display_name="Eleitor")
        test_db.session.add(eleitor)
        test_db.session.flush()
        test_db.session.add(AlbumCurationVote(user_id=eleitor.id, spotify_album_id="alb2", is_canonical=False))
    test_db.session.commit()

    _criar(auth_client, "alb1")

    platina = _platinas(auth_client)[0]
    assert (platina["total_required"], platina["completed_count"]) == (1, 1)
    assert (platina["percentage"], platina["is_platinum"]) == (100, True)


def test_lista_mostra_progresso_incompleto_e_artista_sem_album(auth_client, user_mock, test_db, semear):
    semear({"alb1": ("Um", True), "alb2": ("Dois", True)})
    semear({}, artista="art2")
    test_db.session.add(AlbumReview(user_id=user_mock.id, spotify_album_id="alb1", album_name="Um", artist_name="B"))
    _dar_medalha(test_db, user_mock, "art1")
    _dar_medalha(test_db, user_mock, "art2")

    platinas = {p["spotify_artist_id"]: p for p in _platinas(auth_client)}

    assert (platinas["art1"]["percentage"], platinas["art1"]["is_platinum"]) == (50, False)
    assert (platinas["art2"]["percentage"], platinas["art2"]["is_platinum"]) == (100, True)


def test_lista_nao_mistura_discos_de_mesmo_nome_de_artistas_diferentes(auth_client, user_mock, test_db, semear):
    semear({"alb1": ("Homônimo", True)})
    semear({"alb2": ("Homônimo", True)}, artista="art2")
    test_db.session.add(AlbumReview(user_id=user_mock.id, spotify_album_id="alb1", album_name="H", artist_name="B"))
    _dar_medalha(test_db, user_mock, "art1")
    _dar_medalha(test_db, user_mock, "art2")

    assert {p["spotify_artist_id"]: p["percentage"] for p in _platinas(auth_client)} == {"art1": 100, "art2": 0}


def test_lista_faz_o_mesmo_numero_de_consultas_com_mais_trofeus(auth_client, user_mock, test_db, semear):
    def contar():
        consultas = []

        def anotar(conn, cursor, statement, *args):
            consultas.append(statement)
        event.listen(test_db.engine, "before_cursor_execute", anotar)
        try:
            _platinas(auth_client)
        finally:
            event.remove(test_db.engine, "before_cursor_execute", anotar)
        return len(consultas)

    semear({"alb1": ("Um", True)})
    _dar_medalha(test_db, user_mock, "art1")
    com_um = contar()
    for i in range(2, 6):
        semear({f"alb{i}": ("Um", True)}, artista=f"art{i}")
        _dar_medalha(test_db, user_mock, f"art{i}")

    assert contar() == com_um


def test_edicao_nova_no_banco_nao_tira_a_medalha_ao_abrir_o_artista(auth_client, user_mock, test_db, semear):
    """A página do artista enxerga na hora o álbum que entrou no banco, como a reavaliação da review."""
    user_mock.token_expires_at = 4102444800  # 01/01/2100: a rota não tenta renovar
    semear({"alb1": ("Um", True)})

    def abrir_artista():
        resposta = auth_client.get("/api/artists/art1/discography")
        assert resposta.status_code == 200
        return resposta.get_json()["data"]["stats"]

    assert abrir_artista()["is_platinum"] is False

    # Outra edição do mesmo disco, aberta depois da visita à página
    test_db.session.add(Album(spotify_album_id="alb1_deluxe", name="Um (Deluxe)", clean_name="Um",
                              artist_name="Banda", artist_spotify_id="art1", release_date="2021-01-01",
                              is_canonical=True, last_synced_at=datetime.now(timezone.utc)))
    test_db.session.commit()
    _criar(auth_client, "alb1_deluxe")
    conquistada_em = UserPlatinum.query.one().achieved_at

    assert abrir_artista()["is_platinum"] is True
    assert UserPlatinum.query.one().achieved_at == conquistada_em


def test_nao_canonico_de_mesmo_nome_nao_conclui_o_disco(auth_client, user_mock, semear):
    """Avaliar o single "Um" não vale pelo álbum "Um", e o card do álbum abre o álbum."""
    user_mock.token_expires_at = 4102444800
    semear({"single": ("Um", False), "alb1": ("Um", True)})

    _criar(auth_client, "single")
    pagina = auth_client.get("/api/artists/art1/discography").get_json()["data"]

    assert _medalhas() == []
    assert pagina["stats"]["completed_count"] == 0
    assert [d["spotify_album_id"] for d in pagina["discography"]] == ["alb1"]

    _criar(auth_client, "alb1")
    assert _medalhas() == ["art1"]
