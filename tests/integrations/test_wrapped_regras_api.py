"""Playlist e álbum customizado do wrapped."""
from datetime import datetime

import pytest

from app.models import AlbumReview, TrackReview

CUSTOM = "custom:123e4567-e89b-12d3-a456-426614174000"


@pytest.fixture(autouse=True)
def spotify(user_mock, test_db, mock_spotify):
    user_mock.token_expires_at = 4102444800  # 01/01/2100: a rota não tenta renovar
    test_db.session.commit()

    sp = mock_spotify.return_value
    sp.current_user_playlist_create.return_value = {"id": "playlist1"}
    return sp


@pytest.fixture
def avaliar(user_mock, test_db):
    """Grava uma review; cada faixa é a nota, ou None para faixa ignorada."""

    def _avaliar(album_id, notas, dia=1):
        review = AlbumReview(
            user_id=user_mock.id, spotify_album_id=album_id, album_name="Disco",
            artist_name="Banda", created_at=datetime(2026, 4, dia, 12),
        )
        # Gravadas fora de ordem: o desempate é pelo número da faixa, não pela inserção
        review.tracks = [
            TrackReview(
                spotify_track_id=f"{album_id}.{numero}", track_name=f"Faixa {numero}",
                track_number=numero, score=nota, is_ignored=nota is None,
            )
            for numero, nota in reversed(list(enumerate(notas, start=1)))
        ]
        review.update_stats()
        test_db.session.add(review)
        test_db.session.commit()

    return _avaliar


@pytest.fixture
def gerar(auth_client):
    def _gerar():
        resposta = auth_client.post("/api/wrapped/generate-monthly", json={"month": 4, "year": 2026})
        assert resposta.status_code == 200, resposta.get_json()
        return resposta.get_json()["data"]

    return _gerar


def faixas_adicionadas(sp):
    return [uri for chamada in sp.playlist_add_items.call_args_list for uri in chamada.kwargs["items"]]


def uris(*faixas):
    return [f"spotify:track:{faixa}" for faixa in faixas]


def test_melhor_faixa_de_cada_album_na_ordem_de_avaliacao(avaliar, gerar, spotify):
    # Avaliados fora da ordem de gravação, e todos abaixo da antiga nota de corte
    avaliar("C", [4, 3, 1], dia=3)
    avaliar("A", [2, 5, 3], dia=1)
    avaliar("B", [5, 1, 2], dia=2)

    gerar()

    assert faixas_adicionadas(spotify) == uris("A.2", "B.1", "C.1")
    spotify.album_tracks.assert_not_called()


def test_empate_ignorada_e_album_customizado(avaliar, gerar, spotify):
    avaliar("A", [None, 7, 7], dia=1)
    avaliar(CUSTOM, [10], dia=2)
    avaliar("B", [3], dia=2)

    gerar()

    assert faixas_adicionadas(spotify) == uris("A.2", "B.1")


def test_album_avaliado_duas_vezes_nao_repete_faixa(avaliar, gerar, spotify):
    avaliar("A", [9, 1], dia=1)
    avaliar("A", [8, 1], dia=2)

    gerar()

    assert faixas_adicionadas(spotify) == uris("A.1")


def test_mais_de_cem_faixas_vao_em_lotes(avaliar, gerar, spotify):
    for i in range(101):
        avaliar(f"alb{i}", [8], dia=1 + i % 28)

    gerar()

    assert [len(c.kwargs["items"]) for c in spotify.playlist_add_items.call_args_list] == [100, 1]


def test_so_album_customizado_nao_cria_playlist_nem_link(avaliar, gerar, spotify):
    avaliar(CUSTOM, [10])

    dados = gerar()

    assert dados["playlist_url"] is None
    spotify.current_user_playlist_create.assert_not_called()


def test_falha_ao_criar_a_playlist_nao_gera_link(avaliar, gerar, spotify):
    spotify.current_user_playlist_create.side_effect = RuntimeError("Spotify fora")
    avaliar("A", [9])

    dados = gerar()

    assert dados["playlist_url"] is None
