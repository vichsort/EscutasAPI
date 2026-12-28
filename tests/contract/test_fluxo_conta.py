"""Conta na tela de configurações (SettingsView.vue, settings_store.js): nome, exportação e exclusão."""
import json

import pytest

from app.extensions import db, limiter
from app.models import (
    AlbumCurationVote, AlbumReview, Artist, BlogPost, BlogPostMention, Comment, CustomAlbum, CustomAlbumTrack,
    MonthlyMeta, MonthlyWrapped, TierPlaylist, TrackReview, User, UserPlatinum, Vote
)
from app.services import AuthService
from tests.contract.contrato import assert_contrato, dados_da

CONTA = "/api/me/account"


def _renomear(api, nome):
    return api.patch(CONTA, json={"custom_display_name": nome})


# - - - Nome de exibição - - -

def test_conta_sem_nome_proprio_usa_o_do_spotify(api):
    assert dados_da(api.get(CONTA)) == {
        "display_name": "Tracie Tester",
        "custom_display_name": None,
        "spotify_display_name": "Tracie Tester",
        "delete_confirmation": "Tracie Tester",
    }


def test_nome_proprio_e_limpo_e_vazio_volta_ao_do_spotify(api):
    dados = dados_da(_renomear(api, "  Tê \n da   Silva 👩‍🎤 "))
    assert dados["display_name"] == dados["custom_display_name"] == "Tê da Silva 👩‍🎤"
    assert dados_da(api.get(CONTA)) == dados

    for vazio in ("   ", None):
        _renomear(api, "Outro nome")
        dados = dados_da(_renomear(api, vazio))
        assert (dados["display_name"], dados["custom_display_name"]) == ("Tracie Tester", None)


@pytest.mark.parametrize("nome", ["x" * 51, "a\u202eb", "a\u0000b", "\u200d", 7])
def test_nome_invalido_e_recusado(api, nome):
    assert _renomear(api, nome).status_code == 400
    assert dados_da(api.get(CONTA))["custom_display_name"] is None


def test_login_nao_apaga_o_nome_proprio(api, user_mock):
    _renomear(api, "Meu Nome")

    user = AuthService._upsert_user(
        {"id": "tracie_test", "display_name": "Novo no Spotify"},
        {"access_token": "a", "refresh_token": "r", "expires_at": 4102444800},
    )

    assert (user.display_name, user.spotify_display_name) == ("Meu Nome", "Novo no Spotify")


def test_nome_proprio_aparece_em_todo_lugar(api, criar_review, user_mock):
    review = criar_review()
    api.post("/api/interactions/comment", json={"target_id": review["id"], "target_type": "REVIEW", "content": "Oi"})
    texto = {"title": "Post novo", "content": "<p>oi</p>"}
    post = dados_da(api.post("/api/blog", json=texto), 201)
    post = dados_da(api.put(f"/api/blog/{post['id']}", json={**texto, "status": "PUBLISHED"}))
    uid = user_mock.id

    leituras = {
        "eu": lambda: dados_da(api.get("/api/me"))["display_name"],
        "perfil": lambda: dados_da(api.get(f"/api/users/{uid}"))["display_name"],
        "review": lambda: dados_da(api.get(f"/api/reviews/{review['id']}"))["author"]["display_name"],
        "biblioteca": lambda: dados_da(api.get("/api/users/me/reviews"))[0]["author"]["display_name"],
        "album": lambda: dados_da(api.get("/api/albums/alb1/reviews"))[0]["author"]["display_name"],
        "post": lambda: dados_da(api.get(f"/api/blog/{post['slug']}"))["author"]["display_name"],
        "blog": lambda: dados_da(api.get("/api/blog"))["items"][0]["author"]["display_name"],
        "feed": lambda: dados_da(api.get("/api/explore/feed"))[0]["author"]["display_name"],
        "mais ativos": lambda: dados_da(api.get("/api/explore/top-reviewers"))[0]["display_name"],
        "comentário": lambda: dados_da(
            api.get(f"/api/interactions/REVIEW/{review['id']}/comments"))[0]["author"]["display_name"],
    }
    # A primeira leitura enche os caches
    assert {k: ler() for k, ler in leituras.items()} == dict.fromkeys(leituras, "Tracie Tester")

    _renomear(api, "Nome Próprio")

    assert {k: ler() for k, ler in leituras.items()} == dict.fromkeys(leituras, "Nome Próprio")
    assert [u["display_name"] for u in dados_da(api.get("/api/users/search?q=próprio"))] == ["Nome Próprio"]
    assert dados_da(api.get("/api/users/search?q=tracie t")) == []


# - - - Exportar e excluir - - -

@pytest.fixture
def conta_cheia(api, criar_review, user_mock, outro_usuario, como_outro, test_db):
    """Uma linha dela em cada tabela, e interações de outra pessoa no conteúdo dela."""
    review = criar_review(is_private=True)
    dela = user_mock.id
    outra_review = criar_review("alb2", "Outro disco", headers=como_outro)
    post = dados_da(api.post("/api/blog", json={
        "title": "Rascunho", "content": "<p>segredo</p>", "status": "DRAFT",
        "mentions": [{"target_type": "ARTIST", "target_id": "art1", "target_name": "Banda"}],
    }), 201)
    album = CustomAlbum(user_id=dela, name="Demo", artist_name="Garagem")
    test_db.session.add(album)
    test_db.session.flush()
    custom_id = album.spotify_album_id
    test_db.session.add(CustomAlbumTrack(custom_album_id=album.id, name="Take", track_number=1))
    if not Artist.query.filter_by(spotify_artist_id="art1").first():
        test_db.session.add(Artist(spotify_artist_id="art1", name="Banda"))
        test_db.session.flush()
    UserPlatinum.query.delete()

    dela_no_outro = Comment(user_id=dela, target_type="REVIEW", target_id=outra_review["id"], content="Discordo")
    test_db.session.add(dela_no_outro)
    test_db.session.flush()
    do_outro_nela = Comment(
        user_id=outro_usuario.id, target_type="REVIEW", target_id=review["id"], content="Concordo")
    test_db.session.add(do_outro_nela)
    test_db.session.flush()
    test_db.session.add_all([
        Vote(user_id=dela, target_type="REVIEW", target_id=outra_review["id"], value=1),
        Vote(user_id=dela, target_type="COMMENT", target_id=do_outro_nela.id, value=1),
        Vote(user_id=outro_usuario.id, target_type="COMMENT", target_id=dela_no_outro.id, value=-1),
        Vote(user_id=outro_usuario.id, target_type="POST", target_id=post["id"], value=1),
        AlbumCurationVote(user_id=dela, spotify_album_id="alb1", is_canonical=True),
        UserPlatinum(user_id=dela, spotify_artist_id="art1", artist_name="Banda"),
        MonthlyMeta(user_id=dela, month=4, year=2026, title="Fase do Jazz"),
        MonthlyWrapped(user_id=dela, month=4, year=2026, playlist_id="pl", playlist_status="READY"),
        TierPlaylist(user_id=dela, tier="S", period="2026", name="S", playlist_id="pl2", playlist_status="READY"),
    ])
    test_db.session.commit()
    # A outra pessoa avalia o álbum customizado dela
    do_custom = criar_review(custom_id, "Demo", headers=como_outro)
    return {"review": review, "outra_review": outra_review, "do_custom": do_custom, "custom_id": custom_id}


def _tabelas_com_dono():
    return [t for t in db.metadata.sorted_tables
            if any(fk.column.table.name == "users" for c in t.columns for fk in c.foreign_keys)]


def test_exportar_traz_tudo_o_que_e_dela_sem_tokens(api, conta_cheia, user_mock):
    resposta = api.get(f"{CONTA}/export")
    dados = dados_da(resposta)

    assert_contrato(dados, {
        "exported_at": str,
        "profile": {"id": str, "spotify_id": str, "display_name": str},
        "settings": {"default_rating_mode": str, "default_review_private": bool},
        "reviews": [{"album_name": str, "is_private": bool, "review_text": str,
                     "tracks": [{"track_name": str, "score": float, "is_ignored": bool}]}],
        "posts": [{"title": str, "content": str, "status": str, "mentions": [{"target_id": str}]}],
        "comments": [{"target_id": str, "content": str}],
        "votes": [{"target_type": str, "value": int}],
        "curation_votes": [{"spotify_album_id": str, "is_canonical": bool}],
        "platinums": [{"artist_name": str}],
        "monthly_titles": [{"title": str}],
        "wrappeds": [{"playlist_url": str}],
        "tier_playlists": [{"tier": str, "period": str, "name": str, "playlist_url": str}],
        "custom_albums": [{"name": str, "tracks": [{"name": str}]}],
    })
    assert [r["is_private"] for r in dados["reviews"]] == [True]
    assert [p["status"] for p in dados["posts"]] == ["DRAFT"]
    assert [c["content"] for c in dados["comments"]] == ["Discordo"]

    texto = json.dumps(dados)
    assert "token" not in texto
    assert user_mock.access_token not in texto and user_mock.refresh_token not in texto


@pytest.mark.parametrize("digitado", ["", "tracie tester", "Outro", "tracie_test"])
def test_confirmacao_errada_nao_apaga_nada(api, conta_cheia, digitado):
    resposta = api.delete(CONTA, json={"confirmation": digitado})

    assert resposta.status_code == 400
    assert resposta.get_json()["message"] == "O nome digitado não confere. Nada foi apagado."
    assert User.query.count() == 2 and AlbumReview.query.count() == 3


@pytest.mark.parametrize("corpo", [{}, {"confirmation": None}, []])
def test_excluir_sem_confirmacao_e_recusado(api, corpo):
    assert api.delete(CONTA, json=corpo).status_code == 400
    assert User.query.count() == 1


def test_excluir_apaga_tudo_o_que_e_dela_e_preserva_o_dos_outros(api, conta_cheia, user_mock, outro_usuario, como_outro):
    dela, dele = user_mock.id, outro_usuario.id
    tabelas = _tabelas_com_dono()

    def linhas(tabela):
        return db.session.execute(db.select(db.func.count()).where(tabela.c.user_id == dela)).scalar()

    # Tabela nova ligada ao usuário precisa entrar em conta_cheia e em delete_account
    assert {t.name: linhas(t) for t in tabelas if not linhas(t)} == {}

    dados_da(api.delete(CONTA, json={"confirmation": " Tracie  Tester "}))
    db.session.expire_all()

    assert {t.name: linhas(t) for t in tabelas} == {t.name: 0 for t in tabelas}
    assert [u.id for u in User.query] == [dele]
    # Nada solto: nem faixas e menções, nem comentários e votos em conteúdo que não existe mais
    ids_de_review = {r.id for r in AlbumReview.query}
    assert {str(i) for i in ids_de_review} == {conta_cheia["outra_review"]["id"], conta_cheia["do_custom"]["id"]}
    assert {t.album_review_id for t in TrackReview.query} == ids_de_review
    assert BlogPostMention.query.count() == Comment.query.count() == Vote.query.count() == 0

    # O álbum customizado some, mas a review da outra pessoa sobre ele continua inteira
    review = dados_da(api.get(f"/api/reviews/{conta_cheia['do_custom']['id']}", headers=como_outro))
    assert (review["album_name"], len(review["tracks"])) == ("Demo", 2)
    pagina = api.get(f"/api/albums/{conta_cheia['custom_id']}/reviews", headers=como_outro)
    assert pagina.status_code == 200 and pagina.get_json()["meta"]["album"]["name"] == "Demo"
    assert "Demo" in [a["name"] for a in dados_da(api.get("/api/explore/trending"))]
    dados_da(api.delete(f"/api/reviews/{conta_cheia['do_custom']['id']}", headers=como_outro))


def test_token_de_conta_excluida_vale_como_sessao_encerrada(api, criar_review, user_mock, como_outro):
    uid = user_mock.id
    review = criar_review()
    assert dados_da(api.get("/api/explore/feed"))
    assert dados_da(api.get(f"/api/users/{uid}/reviews", headers=como_outro))
    dados_da(api.delete(CONTA, json={"confirmation": "Tracie Tester"}))
    db.session.expunge_all()

    for metodo, rota in [("GET", "/api/me"), ("GET", CONTA), ("GET", "/api/users/me"), ("DELETE", CONTA)]:
        assert api.open(rota, method=metodo, json={"confirmation": "x"}).status_code == 401, rota
    # Rota pública continua abrindo, e os caches não mostram mais nada dela
    assert dados_da(api.get("/api/explore/feed")) == []
    assert api.get(f"/api/reviews/{review['id']}").status_code == 404
    assert api.get(f"/api/users/{uid}", headers=como_outro).status_code == 404
    assert not api.get(f"/api/users/{uid}/reviews", headers=como_outro).get_json()["data"]


def test_conta_sem_nome_confirma_com_o_spotify_id(api, user_mock, test_db):
    user_mock.spotify_display_name = None
    test_db.session.commit()
    assert dados_da(api.get(CONTA))["delete_confirmation"] == "tracie_test"

    dados_da(api.delete(CONTA, json={"confirmation": "tracie_test"}))
    assert User.query.count() == 0


def test_falha_no_meio_nao_apaga_nada(api, conta_cheia, monkeypatch):
    def falhar():
        raise RuntimeError("banco caiu")

    monkeypatch.setattr(db.session, "commit", falhar)
    assert api.delete(CONTA, json={"confirmation": "Tracie Tester"}).status_code == 500
    monkeypatch.undo()
    db.session.rollback()

    assert User.query.count() == 2 and AlbumReview.query.count() == 3 and Vote.query.count() == 4


def test_conta_exige_login(client, test_db):
    assert client.get(CONTA).status_code == 401
    assert client.patch(CONTA, json={}).status_code == 401
    assert client.get(f"{CONTA}/export").status_code == 401
    assert client.delete(CONTA, json={"confirmation": "x"}).status_code == 401


def test_exportar_tem_limite(api):
    limiter.enabled = True
    limiter.reset()
    status = [api.get(f"{CONTA}/export").status_code for _ in range(11)]
    limiter.reset()
    assert status == [200] * 10 + [429]


def test_excluir_retira_os_votos_de_curadoria_e_reavalia_as_platinas(
    api, criar_review, como_outro, outro_usuario, um_voto_decide
):
    # Voto dela tirou o disco da platina; sem ela, ele volta a contar, e a outra pessoa o avaliou
    dados_da(api.get("/api/artists/art1/discography"))
    criar_review(headers=como_outro)
    assert UserPlatinum.query.filter_by(user_id=outro_usuario.id).count() == 1
    dados_da(api.post("/api/albums/alb1/curate", json={"is_canonical": False}))
    assert UserPlatinum.query.count() == 0

    dados_da(api.delete(CONTA, json={"confirmation": "Tracie Tester"}))

    assert [m.user_id for m in UserPlatinum.query] == [outro_usuario.id]
