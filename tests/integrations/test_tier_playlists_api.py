"""Playlist de um tier: escolha das faixas, atualização da mesma playlist, nome, falhas e trava."""
from datetime import datetime, timedelta, timezone

import pytest
from flask_jwt_extended import create_access_token
from spotipy.exceptions import SpotifyException

from app.extensions import limiter
from app.models import AlbumReview, TierPlaylist, TrackReview, User

ROTA = "/api/tier-playlists"
LINK = "https://open.spotify.com/playlist/"
CUSTOM = "custom:123e4567-e89b-12d3-a456-426614174000"


@pytest.fixture(autouse=True)
def sem_limite(app):
    limiter.enabled = False
    yield
    limiter.enabled = True


@pytest.fixture(autouse=True)
def spotify(user_mock, test_db, mock_spotify):
    user_mock.token_expires_at = 4102444800
    test_db.session.commit()
    sp = mock_spotify.return_value
    sp.current_user_playlist_create.side_effect = [{"id": f"playlist{n}"} for n in range(1, 10)]
    return sp


@pytest.fixture
def avaliar(user_mock, test_db):
    def _avaliar(album_id, nota=10, quando=datetime(2026, 4, 10, 12), privada=False):
        review = AlbumReview(user_id=user_mock.id, spotify_album_id=album_id, album_name=album_id,
                             artist_name="Banda", created_at=quando, is_private=privada)
        review.tracks = [TrackReview(spotify_track_id=f"{album_id}.1", track_name="Faixa", track_number=1, score=nota)]
        review.update_stats()
        test_db.session.add(review)
        test_db.session.commit()
        return review
    return _avaliar


@pytest.fixture
def salvar(auth_client):
    def _salvar(status=200, tier="S", period="2026-04", name="S de abril"):
        resposta = auth_client.post(ROTA, json={"tier": tier, "period": period, "name": name})
        assert resposta.status_code == status, resposta.get_json()
        return resposta.get_json()["data"] if status == 200 else resposta.get_json()["message"]
    return _salvar


@pytest.fixture
def consultar(auth_client):
    def _consultar(tier="S", period="2026-04"):
        resposta = auth_client.get(ROTA, query_string={"tier": tier, "period": period})
        assert resposta.status_code == 200, resposta.get_json()
        return resposta.get_json()["data"]
    return _consultar


def adicionadas(sp):
    return [uri.split(":")[-1] for c in sp.playlist_add_items.call_args_list for uri in c.kwargs["items"]]


def removidas(sp):
    return [uri.split(":")[-1] for c in sp.playlist_remove_all_occurrences_of_items.call_args_list
            for uri in c.kwargs["items"]]


# --- Quais faixas ---

def test_so_o_tier_e_o_periodo_pedidos_da_maior_nota_para_a_menor(salvar, avaliar, spotify):
    avaliar("bom", 9.5)
    avaliar("melhor", 10)
    avaliar("outro_tier", 8)
    avaliar("outro_mes", 10, datetime(2026, 5, 10, 12))
    avaliar("privada", 10, privada=True)
    avaliar(CUSTOM, 10)

    dados = salvar()

    assert adicionadas(spotify) == ["melhor.1", "bom.1"]
    assert (dados["playlist_status"], dados["playlist_url"], dados["name"]) == ("READY", f"{LINK}playlist1", "S de abril")
    assert spotify.current_user_playlist_create.call_args.kwargs["name"] == "S de abril"


def test_vale_a_review_mais_recente_dentro_do_periodo(salvar, avaliar, spotify):
    avaliar("caiu", 10, datetime(2026, 4, 1, 12))
    avaliar("caiu", 5, datetime(2026, 4, 20, 12))
    avaliar("caiu_depois", 10, datetime(2026, 4, 1, 12))
    avaliar("caiu_depois", 5, datetime(2026, 5, 20, 12))

    salvar()
    assert adicionadas(spotify) == ["caiu_depois.1"]

    assert "review pública" in salvar(status=400, period="all")


def test_privada_mais_recente_nao_esconde_a_publica(salvar, avaliar, spotify):
    avaliar("a", 10, datetime(2026, 4, 1, 12))
    avaliar("a", 5, datetime(2026, 4, 20, 12), privada=True)

    salvar()

    assert adicionadas(spotify) == ["a.1"]


# --- A mesma playlist ---

def test_salvar_de_novo_atualiza_so_a_diferenca(salvar, avaliar, spotify):
    avaliar("sai", 10, datetime(2026, 4, 1, 12))
    avaliar("fica", 10)
    salvar()
    avaliar("sai", 5, datetime(2026, 4, 20, 12))
    avaliar("entra", 10)

    dados = salvar()

    assert dados["playlist_url"] == f"{LINK}playlist1"
    assert spotify.current_user_playlist_create.call_count == 1
    assert sorted(adicionadas(spotify)) == ["entra.1", "fica.1", "sai.1"]
    assert removidas(spotify) == ["sai.1"]
    spotify.playlist_change_details.assert_not_called()


def test_o_mes_inteiro_escrito_como_intervalo_e_a_mesma_playlist(salvar, avaliar, consultar):
    avaliar("a")
    primeira = salvar()

    assert salvar(period="2026-04-01_2026-04-30")["playlist_url"] == primeira["playlist_url"]
    assert consultar(period="2026-04-01_2026-04-30")["period"] == "2026-04"
    assert TierPlaylist.query.count() == 1


def test_cada_tier_e_cada_periodo_tem_a_sua(salvar, avaliar):
    avaliar("a", 10)
    avaliar("b", 8)

    urls = {salvar()["playlist_url"], salvar(tier="A")["playlist_url"], salvar(period="all")["playlist_url"]}

    assert len(urls) == 3


def test_playlist_que_nao_existe_mais_e_recriada_com_o_nome_novo(salvar, avaliar, spotify):
    avaliar("a")
    salvar()
    spotify.current_user_follow_playlist.side_effect = SpotifyException(404, -1, "Not found")

    dados = salvar(name="Outro nome")

    assert (dados["playlist_url"], dados["name"]) == (f"{LINK}playlist2", "Outro nome")
    assert spotify.current_user_playlist_create.call_args.kwargs["name"] == "Outro nome"
    spotify.playlist_change_details.assert_not_called()


def test_tier_vazio_esvazia_a_que_existe(salvar, avaliar, spotify, test_db):
    a = avaliar("a")
    salvar()
    a.is_private = True
    test_db.session.commit()

    dados = salvar()

    assert removidas(spotify) == ["a.1"]
    assert (dados["playlist_status"], dados["playlist_url"]) == ("NO_TRACKS", None)


def test_tier_vazio_sem_playlist_explica_e_nao_guarda_nada(salvar, spotify):
    assert "tier S" in salvar(status=400)
    spotify.current_user_playlist_create.assert_not_called()
    assert TierPlaylist.query.count() == 0


# --- Nome ---

def test_mudar_o_nome_renomeia(salvar, avaliar, consultar, spotify):
    avaliar("a")
    salvar()

    salvar(name="  Só pedrada  ")

    spotify.playlist_change_details.assert_called_once_with("playlist1", name="Só pedrada")
    assert consultar()["name"] == "Só pedrada"


def test_falha_ao_renomear_guarda_o_antigo_e_tenta_de_novo(salvar, avaliar, spotify):
    avaliar("a")
    salvar()
    spotify.playlist_change_details.side_effect = RuntimeError("fora")

    dados = salvar(name="Novo")
    assert (dados["name"], dados["playlist_status"]) == ("S de abril", "OUTDATED")

    spotify.playlist_change_details.side_effect = None
    dados = salvar(name="Novo")
    assert (dados["name"], dados["playlist_status"]) == ("Novo", "READY")


# --- Falhas e trava ---

def test_falha_ao_criar_e_corrigida_na_proxima(salvar, avaliar, spotify):
    avaliar("a")
    spotify.current_user_playlist_create.side_effect = [RuntimeError("fora"), {"id": "playlist1"}]

    primeira = salvar()
    assert (primeira["playlist_status"], primeira["playlist_url"]) == ("FAILED", None)

    segunda = salvar(name="Outro")
    assert (segunda["playlist_status"], segunda["name"]) == ("READY", "Outro")


@pytest.mark.parametrize("minutos, status", [(1, 409), (30, 200)], ids=["em_andamento", "processo_caiu"])
def test_uma_geracao_por_vez(salvar, consultar, avaliar, user_mock, test_db, minutos, status):
    avaliar("a")
    test_db.session.add(TierPlaylist(
        user_id=user_mock.id, tier="S", period="2026-04", name="S",
        generating_since=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=minutos)))
    test_db.session.commit()
    assert consultar()["is_generating"] is (status == 409)

    salvar(status=status)

    assert consultar()["is_generating"] is (status == 409)


# --- Entrada, consulta e acesso ---

@pytest.mark.parametrize("troca", [
    {"tier": "Z"}, {"tier": None}, {"period": "abril"}, {"period": "2026-13"}, {"period": None},
    {"name": "   "}, {"name": ""}, {"name": "a" * 101}, {"name": None}, {"extra": 1},
])
def test_corpo_invalido(auth_client, avaliar, troca):
    avaliar("a")
    corpo = {"tier": "S", "period": "2026-04", "name": "S", **troca}

    resposta = auth_client.post(ROTA, json=corpo)

    assert resposta.status_code == 400 and resposta.get_json()["message"]


def test_periodo_que_nao_comecou(salvar):
    assert "ainda não começou" in salvar(status=400, period="2100")


def test_consulta_antes_de_criar(consultar, spotify):
    dados = consultar(period="all")

    assert (dados["generated_at"], dados["name"], dados["is_generating"]) == (None, None, False)
    spotify.current_user_playlist_create.assert_not_called()


def test_cada_usuario_so_ve_a_sua(salvar, avaliar, client, test_db):
    avaliar("a")
    salvar()
    outro = User(spotify_id="outro", display_name="Outro", access_token="t", refresh_token="r",
                 token_expires_at=4102444800)
    test_db.session.add(outro)
    test_db.session.commit()
    headers = {"Authorization": f"Bearer {create_access_token(identity=str(outro.id))}"}

    assert client.get(f"{ROTA}?tier=S&period=2026-04", headers=headers).get_json()["data"]["playlist_url"] is None
    resposta = client.post(ROTA, json={"tier": "S", "period": "2026-04", "name": "S"}, headers=headers)
    assert resposta.status_code == 400


def test_exige_login(client):
    assert client.get(f"{ROTA}?tier=S&period=all").status_code == 401
    assert client.post(ROTA, json={"tier": "S", "period": "all", "name": "S"}).status_code == 401


def test_limite_de_5_por_minuto(auth_client):
    limiter.enabled = True
    limiter.reset()

    status = [auth_client.post(ROTA, json={}).status_code for _ in range(6)]
    limiter.reset()

    assert status == [400] * 5 + [429]
