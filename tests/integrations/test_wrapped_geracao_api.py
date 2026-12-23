"""Wrapped: validação do mês, privacidade, geração repetida, simultânea e com falhas."""
import json
import threading
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
from flask_jwt_extended import create_access_token
from spotipy.exceptions import SpotifyException, SpotifyOauthError

from app.exceptions import SpotifyRateLimitError
from app.extensions import limiter
from app.models import AlbumReview, BlogPost, MonthlyWrapped, TrackReview, User
from app.services import BlogService, SpotifyService

ROTA = "/api/wrapped/generate-monthly"
CUSTOM = "custom:123e4567-e89b-12d3-a456-426614174000"
LINK = "https://open.spotify.com/playlist/"


@pytest.fixture(autouse=True)
def sem_limite(app):
    limiter.enabled = False
    yield
    limiter.enabled = True


@pytest.fixture(autouse=True)
def spotify(user_mock, test_db, mock_spotify):
    user_mock.token_expires_at = 4102444800  # 01/01/2100: a rota não tenta renovar
    test_db.session.commit()

    sp = mock_spotify.return_value
    sp.album.side_effect = lambda id_: {"name": f"Disco {id_}", "artists": [{"name": "Banda"}], "images": []}
    sp.current_user_playlist_create.side_effect = [{"id": f"playlist{n}"} for n in range(1, 10)]
    return sp


@pytest.fixture
def avaliar(user_mock, test_db):
    def _avaliar(album_id, nota=8, quando=datetime(2026, 4, 10, 12), **campos):
        review = AlbumReview(user_id=user_mock.id, spotify_album_id=album_id, album_name=f"Disco {album_id}",
                             artist_name="Banda", created_at=quando, is_private=campos.pop("is_private", False))
        review.tracks = [TrackReview(spotify_track_id=f"{album_id}.1", track_name="Faixa", track_number=1, score=nota)]
        review.update_stats()
        test_db.session.add(review)
        test_db.session.flush()
        # Depois do INSERT: nele, o SQLAlchemy troca None pelo valor padrão da coluna
        for campo, valor in campos.items():
            setattr(review, campo, valor)
        test_db.session.commit()
        return review
    return _avaliar


@pytest.fixture
def gerar(auth_client):
    def _gerar(status=200, month=4, year=2026):
        resposta = auth_client.post(ROTA, json={"month": month, "year": year})
        assert resposta.status_code == status, resposta.get_json()
        return resposta.get_json()["data"] if status == 200 else resposta.get_json()
    return _gerar


@pytest.fixture
def consultar(auth_client):
    def _consultar(month=4, year=2026):
        resposta = auth_client.get("/api/wrapped/monthly", query_string={"month": month, "year": year})
        assert resposta.status_code == 200, resposta.get_json()
        return resposta.get_json()["data"]
    return _consultar


@pytest.fixture
def relogio(monkeypatch):
    def _fixar(agora_utc):
        class Relogio(datetime):
            @classmethod
            def now(cls, tz=None):
                return agora_utc.replace(tzinfo=timezone.utc).astimezone(tz)
        monkeypatch.setattr("app.utils.date_util.datetime", Relogio)
    return _fixar


def adicionadas(sp):
    return [uri.split(":")[-1] for c in sp.playlist_add_items.call_args_list for uri in c.kwargs["items"]]


def removidas(sp):
    return [uri.split(":")[-1] for c in sp.playlist_remove_all_occurrences_of_items.call_args_list
            for uri in c.kwargs["items"]]


# --- Mês pedido e mensagens de erro ---

@pytest.mark.parametrize("corpo", [
    {"month": 13, "year": 2026}, {"month": 0, "year": 2026}, {"month": -1, "year": 2026},
    {"month": "4", "year": 2026}, {"month": "abril", "year": 2026}, {"month": None, "year": 2026},
    {"month": 4, "year": None}, {"month": 4, "year": "2026"}, {"month": 4, "year": 0},
    {"month": 4.5, "year": 2026}, {"month": True, "year": 2026}, {"month": [4], "year": 2026},
    {"month": 4, "year": 10 ** 30},
    [], [4, 2026], "abril", 4, None, False,
])
def test_corpo_invalido_responde_400_com_texto(auth_client, avaliar, corpo):
    # A review do mês atual denuncia corpo inválido tratado como "sem mês"
    avaliar("a", quando=datetime.now(timezone.utc))

    # Em texto: com json=None, o cliente de teste não manda corpo nenhum
    resposta = auth_client.post(ROTA, data=json.dumps(corpo), content_type="application/json")

    assert resposta.status_code == 400, resposta.get_json()
    assert resposta.get_json()["message"]
    assert BlogPost.query.count() == 0


def test_json_malformado_responde_400(auth_client, avaliar):
    avaliar("a", quando=datetime.now(timezone.utc))

    resposta = auth_client.post(ROTA, data="{month: 4", content_type="application/json")

    assert resposta.status_code == 400


def test_sem_corpo_usa_o_mes_atual(auth_client, avaliar):
    avaliar("a", quando=datetime.now(timezone.utc))

    assert auth_client.post(ROTA).status_code == 200


def test_mes_sem_reviews_explica_o_motivo(gerar):
    assert "Abril de 2026" in gerar(status=400)["message"]


def test_mes_futuro_e_o_de_brasilia(gerar, relogio, avaliar):
    # 1º de maio às 02h30 em UTC ainda é abril em Brasília
    relogio(datetime(2026, 5, 1, 2, 30))
    avaliar("a", quando=datetime(2026, 5, 10, 12))

    assert "ainda não começou" in gerar(status=400, month=5)["message"]


def test_mes_atual_pode_ser_gerado_e_o_texto_nao_diz_que_acabou(gerar, relogio, avaliar, test_db):
    avaliar("a")
    relogio(datetime(2026, 4, 20, 12))
    parcial = test_db.session.get(BlogPost, gerar()["post_id"]).content
    assert "ainda não acabou" in parcial

    relogio(datetime(2026, 5, 2, 12))
    completo = test_db.session.get(BlogPost, gerar()["post_id"]).content
    assert "acabou e" in completo and "ainda não acabou" not in completo


# --- Privacidade e melhor do mês ---

def test_review_privada_fica_fora_de_tudo(gerar, avaliar, spotify, test_db):
    avaliar("publico", nota=6)
    avaliar("segredo", nota=10, is_private=True)

    post = test_db.session.get(BlogPost, gerar()["post_id"])

    assert adicionadas(spotify) == ["publico.1"]
    assert "segredo" not in post.content and "publico" in post.content
    assert "6.0 / 10" in post.content and "10.0 / 10" not in post.content
    assert "por 1 álbum." in post.summary and "1 álbum</strong>" in post.content
    assert [m.target_id for m in post.mentions] == ["publico"]


def test_mes_so_com_privadas_nao_gera(gerar, avaliar, spotify):
    avaliar("segredo", is_private=True)

    assert "públicas" in gerar(status=400)["message"]
    spotify.current_user_playlist_create.assert_not_called()


def test_todas_viraram_privadas_esvazia_a_playlist(gerar, consultar, avaliar, spotify, test_db):
    a, b = avaliar("a"), avaliar("b")
    gerar()
    a.is_private = b.is_private = True
    test_db.session.commit()

    assert "públicas" in gerar(status=400)["message"]

    assert sorted(removidas(spotify)) == ["a.1", "b.1"]
    situacao = consultar()
    assert (situacao["playlist_status"], situacao["playlist_url"]) == ("NO_TRACKS", None)
    assert situacao["is_generating"] is False

    # Já vazia: pedir de novo não volta ao Spotify
    gerar(status=400)
    assert len(removidas(spotify)) == 2


def test_falha_ao_esvaziar_avisa_e_tenta_de_novo_na_proxima(gerar, consultar, avaliar, spotify, test_db):
    a = avaliar("a")
    gerar()
    a.is_private = True
    test_db.session.commit()
    spotify.playlist_remove_all_occurrences_of_items.side_effect = RuntimeError("Spotify fora")

    assert "ainda estão na playlist" in gerar(status=400)["message"]
    # O link continua à mostra: as faixas ainda estão lá
    assert (consultar()["playlist_status"], consultar()["playlist_url"]) == ("OUTDATED", f"{LINK}playlist1")

    spotify.playlist_remove_all_occurrences_of_items.side_effect = None
    assert "ainda estão na playlist" not in gerar(status=400)["message"]
    assert consultar()["playlist_status"] == "NO_TRACKS"


def test_playlist_esvaziada_volta_a_ser_usada(gerar, avaliar, spotify, test_db):
    a = avaliar("a")
    gerar()
    a.is_private = True
    test_db.session.commit()
    gerar(status=400)
    a.is_private = False
    test_db.session.commit()

    dados = gerar()

    assert (dados["playlist_status"], dados["playlist_url"]) == ("READY", f"{LINK}playlist1")
    assert adicionadas(spotify) == ["a.1", "a.1"]


def test_sem_nenhuma_media_tambem_tira_as_que_viraram_privadas(gerar, avaliar, spotify, test_db):
    a = avaliar("a")
    gerar()
    a.is_private = True
    test_db.session.commit()
    avaliar("sem_media", average_score=None)

    assert "nota" in gerar(status=400)["message"]

    assert removidas(spotify) == ["a.1"]


def test_review_sem_media_nao_e_a_melhor(gerar, avaliar, test_db):
    avaliar("boa", nota=7)
    avaliar("sem_media", average_score=None)

    assert "Disco boa" in test_db.session.get(BlogPost, gerar()["post_id"]).content


def test_mes_sem_nenhuma_media_nao_gera(gerar, avaliar):
    avaliar("sem_media", average_score=None)

    assert "nota" in gerar(status=400)["message"]
    assert BlogPost.query.count() == 0


# --- Gerar de novo ---

def test_gerar_de_novo_reaproveita_playlist_e_rascunho(gerar, avaliar, spotify):
    avaliar("a")
    primeira, segunda = gerar(), gerar()

    assert BlogPost.query.count() == 1
    assert spotify.current_user_playlist_create.call_count == 1
    assert adicionadas(spotify) == ["a.1"]
    assert (primeira["post_action"], segunda["post_action"]) == ("CREATED", "UPDATED")
    assert (segunda["post_id"], segunda["playlist_url"]) == (primeira["post_id"], f"{LINK}playlist1")


def test_rascunho_intocado_e_playlist_acompanham_as_reviews(gerar, avaliar, spotify, test_db):
    avaliar("a", nota=7)
    b = avaliar("b", nota=6)
    slug = gerar()["post_slug"]
    avaliar("c", nota=9)
    b.is_private = True
    test_db.session.commit()

    dados = gerar()

    assert adicionadas(spotify) == ["a.1", "b.1", "c.1"]
    assert removidas(spotify) == ["b.1"]
    post = test_db.session.get(BlogPost, dados["post_id"])
    assert "Disco c" in post.content and post.slug == slug
    assert [m.target_id for m in post.mentions] == ["c"]


@pytest.mark.parametrize("alteracao", [
    {"content": "<p>Meu texto</p>"}, {"title": "Outro título"}, {"cover_image_url": "https://img/x.jpg"},
    {"status": "PUBLISHED"},
], ids=["texto", "titulo", "capa", "publicado"])
def test_nao_sobrescreve_o_que_o_usuario_mudou(gerar, avaliar, auth_client, alteracao, spotify):
    avaliar("a")
    post_id = gerar()["post_id"]
    antes = auth_client.put(f"/api/blog/{post_id}", json=alteracao).get_json()["data"]
    avaliar("b", nota=10)

    dados = gerar()

    assert dados["post_action"] == "KEPT"
    assert dados["post_id"] == post_id and BlogPost.query.count() == 1
    assert auth_client.get(f"/api/blog/my-posts/{post_id}").get_json()["data"] == antes
    assert adicionadas(spotify) == ["a.1", "b.1"]  # a playlist acompanha mesmo assim


def test_rascunho_excluido_ganha_outro_com_a_mesma_playlist(gerar, consultar, avaliar, auth_client, spotify):
    avaliar("a")
    primeiro = gerar()["post_id"]
    assert auth_client.delete(f"/api/blog/{primeiro}").status_code == 200
    assert consultar()["post_id"] is None

    dados = gerar()

    assert dados["post_action"] == "CREATED" and dados["post_id"] != primeiro
    assert dados["playlist_url"] == f"{LINK}playlist1"
    assert spotify.current_user_playlist_create.call_count == 1


def test_playlist_apagada_volta_para_a_biblioteca(gerar, avaliar, spotify):
    # No Spotify, apagar é só deixar de seguir: a mesma playlist volta, com o mesmo link
    avaliar("a")
    gerar()
    spotify.current_user_follow_playlist.assert_not_called()

    gerar()

    spotify.current_user_follow_playlist.assert_called_once_with("playlist1")


def test_playlist_que_nao_existe_mais_e_recriada_inteira(gerar, avaliar, spotify, test_db):
    avaliar("a")
    gerar()
    spotify.current_user_follow_playlist.side_effect = SpotifyException(404, -1, "Not found")
    spotify.playlist_add_items.reset_mock()

    dados = gerar()

    assert dados["playlist_url"] == f"{LINK}playlist2"
    assert adicionadas(spotify) == ["a.1"]
    conteudo = test_db.session.get(BlogPost, dados["post_id"]).content
    assert "playlist2" in conteudo and "playlist1" not in conteudo


def test_falha_ao_atualizar_mantem_o_link_que_ja_funcionava(gerar, avaliar, spotify, test_db):
    avaliar("a")
    gerar()
    avaliar("b")
    spotify.playlist_add_items.side_effect = RuntimeError("Spotify fora")

    dados = gerar()

    assert (dados["playlist_status"], dados["playlist_url"]) == ("OUTDATED", f"{LINK}playlist1")
    assert "playlist1" in test_db.session.get(BlogPost, dados["post_id"]).content


def test_cada_mes_e_cada_usuario_tem_o_seu(gerar, avaliar, client, test_db):
    avaliar("a")
    avaliar("m", quando=datetime(2026, 3, 10, 12))
    outro = User(spotify_id="outro", display_name="Outro", access_token="t", refresh_token="r",
                 token_expires_at=4102444800)
    test_db.session.add(outro)
    test_db.session.commit()
    abril, marco = gerar(), gerar(month=3)
    assert abril["post_id"] != marco["post_id"] and abril["playlist_url"] != marco["playlist_url"]

    resposta = client.get("/api/wrapped/monthly?month=4&year=2026", headers={
        "Authorization": f"Bearer {create_access_token(identity=str(outro.id))}"})

    assert resposta.get_json()["data"]["post_id"] is None


# --- Falhas no meio do caminho ---

def test_sem_playlist_por_falha_e_depois_completa_o_rascunho(gerar, avaliar, spotify, test_db):
    avaliar("a")
    spotify.current_user_playlist_create.side_effect = [RuntimeError("fora"), {"id": "playlist1"}]

    primeira = gerar()
    assert (primeira["playlist_status"], primeira["playlist_url"]) == ("FAILED", None)

    segunda = gerar()
    assert (segunda["playlist_status"], segunda["post_id"]) == ("READY", primeira["post_id"])
    assert "playlist1" in test_db.session.get(BlogPost, segunda["post_id"]).content


def test_so_customizado_diz_que_nao_ha_faixas(gerar, avaliar):
    avaliar(CUSTOM)

    dados = gerar()

    assert (dados["playlist_status"], dados["playlist_url"]) == ("NO_TRACKS", None)
    assert dados["post_id"]


def test_playlist_pela_metade_continua_de_onde_parou(gerar, avaliar, spotify):
    for i in range(101):
        avaliar(f"alb{i:03}", quando=datetime(2026, 4, 1, 12) + timedelta(minutes=i))
    spotify.playlist_add_items.side_effect = [None, RuntimeError("caiu no segundo lote")]
    assert gerar()["playlist_status"] == "FAILED"
    spotify.playlist_add_items.reset_mock(side_effect=True)

    dados = gerar()

    assert dados["playlist_status"] == "READY"
    assert adicionadas(spotify) == ["alb100.1"]
    assert spotify.current_user_playlist_create.call_count == 1


def test_falha_ao_salvar_o_post_nao_perde_a_playlist(gerar, consultar, avaliar, spotify, monkeypatch):
    avaliar("a")
    with monkeypatch.context() as m:
        m.setattr(BlogService, "add_draft", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("banco")))
        gerar(status=500)
    situacao = consultar()
    assert (situacao["post_id"], situacao["is_generating"]) == (None, False)

    dados = gerar()

    assert dados["playlist_url"] == f"{LINK}playlist1"
    assert spotify.current_user_playlist_create.call_count == 1
    assert BlogPost.query.count() == 1


def test_limite_do_spotify_chega_com_o_status_proprio(gerar, avaliar, spotify):
    avaliar("a")
    spotify.album.side_effect = SpotifyRateLimitError(quota_exceeded=True, retry_after=60)

    corpo = gerar(status=503)

    assert "Spotify" in corpo["message"] and corpo["retry_after"] == 60
    spotify.current_user_playlist_create.assert_not_called()
    assert BlogPost.query.count() == 0


def test_album_que_o_spotify_nao_devolve_usa_os_dados_da_review(gerar, avaliar, spotify, test_db):
    avaliar("a", cover_url="https://img/a.jpg")
    spotify.album.side_effect = SpotifyException(404, -1, "Not found")

    post = test_db.session.get(BlogPost, gerar()["post_id"])

    assert "Disco a" in post.content and post.cover_image_url == "https://img/a.jpg"


# --- Duas requisições ao mesmo tempo ---

def test_segunda_requisicao_durante_a_geracao_recebe_409(app, gerar, consultar, avaliar, spotify, user_mock):
    avaliar("a")
    headers = {"Authorization": f"Bearer {create_access_token(identity=str(user_mock.id))}"}
    durante = {}

    def criar_playlist(**kwargs):
        # Outra aba, com a própria conexão ao banco, enquanto a primeira espera o Spotify
        def outra_aba():
            with app.app_context():
                cliente = app.test_client()
                durante["post"] = cliente.post(ROTA, json={"month": 4, "year": 2026}, headers=headers)
                durante["get"] = cliente.get("/api/wrapped/monthly?month=4&year=2026", headers=headers)
        aba = threading.Thread(target=outra_aba)
        aba.start()
        aba.join(timeout=20)
        return {"id": "playlist1"}

    spotify.current_user_playlist_create.side_effect = criar_playlist
    gerar()

    assert durante["post"].status_code == 409 and durante["post"].get_json()["message"]
    assert durante["get"].get_json()["data"]["is_generating"] is True
    assert spotify.current_user_playlist_create.call_count == 1
    assert BlogPost.query.count() == 1
    assert consultar()["is_generating"] is False


def test_usuarios_diferentes_no_mesmo_mes_nao_disputam_o_slug(app, avaliar, user_mock, test_db):
    # O título é o mesmo para todos: na virada do mês, várias pessoas geram juntas
    ids = [user_mock.id]
    for n in range(3):
        outro = User(spotify_id=f"u{n}", display_name="Outro", access_token="t", refresh_token="r",
                     token_expires_at=4102444800)
        test_db.session.add(outro)
        test_db.session.flush()
        ids.append(outro.id)
    for id_ in ids:
        avaliar(CUSTOM, user_id=id_)
    tokens = [create_access_token(identity=str(id_)) for id_ in ids]
    largada, status = threading.Barrier(len(ids)), []

    def _gerar(token):
        with app.app_context():
            largada.wait(timeout=10)
            status.append(app.test_client().post(
                ROTA, json={"month": 4, "year": 2026}, headers={"Authorization": f"Bearer {token}"}).status_code)

    abas = [threading.Thread(target=_gerar, args=(token,)) for token in tokens]
    [aba.start() for aba in abas]
    [aba.join(timeout=20) for aba in abas]

    assert status == [200] * len(ids)
    assert BlogPost.query.count() == len(ids)


@pytest.mark.parametrize("minutos, status", [(1, 409), (30, 200)], ids=["em_andamento", "processo_caiu"])
def test_trava_abandonada_vence(gerar, avaliar, user_mock, test_db, minutos, status):
    avaliar("a")
    test_db.session.add(MonthlyWrapped(
        user_id=user_mock.id, month=4, year=2026,
        generating_since=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=minutos)))
    test_db.session.commit()

    gerar(status=status)


# --- Consulta e limite ---

def test_consulta_antes_e_depois_de_gerar(gerar, consultar, avaliar, spotify):
    avaliar("a")
    antes = consultar()
    assert antes["generated_at"] is None and antes["post_id"] is None and antes["is_generating"] is False
    spotify.current_user_playlist_create.assert_not_called()

    gerado = gerar()
    gerado.pop("post_action")

    assert consultar() == gerado
    assert gerado["post_status"] == "DRAFT" and gerado["generated_at"]


@pytest.mark.parametrize("query", ["", "month=4", "month=13&year=2026", "month=abril&year=2026"])
def test_consulta_invalida(auth_client, query):
    assert auth_client.get(f"/api/wrapped/monthly?{query}").status_code == 400


def test_rotas_exigem_login(client):
    assert client.post(ROTA, json={"month": 4, "year": 2026}).status_code == 401
    assert client.get("/api/wrapped/monthly?month=4&year=2026").status_code == 401


def test_gerar_e_limitado_a_5_por_minuto(auth_client):
    limiter.enabled = True
    limiter.reset()

    # Mês inválido de propósito: conta no limite e não chega ao Spotify
    status = [auth_client.post(ROTA, json={"month": 13, "year": 2026}).status_code for _ in range(6)]
    limiter.reset()

    assert status == [400] * 5 + [429]


def test_token_recusado_401_e_spotify_fora_503(gerar, avaliar, user_mock, test_db, monkeypatch):
    avaliar("a")
    user_mock.token_expires_at = 1
    test_db.session.commit()
    oauth = MagicMock()
    monkeypatch.setattr(SpotifyService, "get_oauth_object", lambda redirect_uri=None: oauth)

    oauth.refresh_access_token.side_effect = SpotifyOauthError("x", error="invalid_grant")
    gerar(status=401)
    oauth.refresh_access_token.side_effect = RuntimeError("fora")
    gerar(status=503)
    assert BlogPost.query.count() == 0
