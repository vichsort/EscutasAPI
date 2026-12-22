"""O dia e o mês são sempre os de Brasília; o banco continua em UTC."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from app.extensions import cache
from app.models import AlbumReview, BlogPost, TrackReview
from app.services import StatsService
from app.utils import get_monthly_summary

BRASILIA = ZoneInfo("America/Sao_Paulo")
# 22/12 às 23h30 em Brasília já é 23/12 em UTC
NOITE_22 = datetime(2026, 12, 23, 2, 30)
# 31/12/2026 às 23h30 em Brasília já é 2027 em UTC
VIRADA_DO_ANO = datetime(2027, 1, 1, 2, 30)


@pytest.fixture
def api(auth_client, user_mock, test_db, mock_spotify):
    cache.clear()
    user_mock.token_expires_at = 4102444800  # 01/01/2100: a rota não tenta renovar
    test_db.session.commit()

    sp = mock_spotify.return_value
    sp.album.return_value = {"name": "Disco", "artists": [{"name": "Banda"}], "images": []}
    sp.current_user_playlist_create.return_value = {"id": "playlist1"}
    yield auth_client
    cache.clear()


@pytest.fixture
def relogio(monkeypatch):
    """Fixa o "agora" (em UTC) usado para calcular o dia e a data padrão da review."""
    def _fixar(agora_utc):
        class Relogio(datetime):
            @classmethod
            def now(cls, tz=None):
                return agora_utc.replace(tzinfo=timezone.utc).astimezone(tz)

        for modulo in ("app.utils.date_util", "app.schemas.review"):
            monkeypatch.setattr(f"{modulo}.datetime", Relogio)
    return _fixar


@pytest.fixture
def gravar(user_mock, test_db):
    """Grava direto no banco uma review feita no instante `quando` (UTC)."""
    def _gravar(quando, album_id="alb1"):
        review = AlbumReview(
            user_id=user_mock.id, spotify_album_id=album_id, album_name="Disco", artist_name="Banda",
            artist_genres=["rock"], created_at=quando,
        )
        review.tracks = [TrackReview(spotify_track_id="t1", track_name="Faixa", track_number=1, score=9.0)]
        review.update_stats()
        test_db.session.add(review)
        test_db.session.commit()
    return _gravar


def _publicar(api, **extra):
    return api.post("/api/reviews", json={
        "album": {"name": "Disco", "artist": "Banda"},
        "tracks": [{"name": "Faixa", "track_number": 1, "userScore": 8}],
        **extra,
    })


def _calendario(api, month, year):
    dados = api.get("/api/users/me/calendar", query_string={"month": month, "year": year}).get_json()["data"]
    return {dia: len(reviews) for dia, reviews in dados.items()}


def _dia_em_brasilia(iso):
    return datetime.fromisoformat(iso).astimezone(BRASILIA).date()


def test_review_das_23h30_fica_no_dia_certo(api, relogio):
    relogio(NOITE_22)

    review = _publicar(api).get_json()["data"]

    assert review["created_at"] == "2026-12-23T02:30:00+00:00"
    assert _calendario(api, 12, 2026) == {"22": 1}
    assert api.get("/api/me").get_json()["data"]["current_streak"] == 1


@pytest.mark.parametrize("escolhida, dia, mes", [("15/04/2026", 15, 4), ("01/04/2026", 1, 4), ("30/04/2026", 30, 4)])
def test_data_escolhida_aparece_no_mesmo_dia(api, escolhida, dia, mes):
    review = _publicar(api, listened_date=escolhida).get_json()["data"]

    assert _dia_em_brasilia(review["created_at"]) == date(2026, mes, dia)
    assert _calendario(api, mes, 2026) == {str(dia): 1}


@pytest.mark.parametrize("enviada", ["2026-12-22T23:30:00-03:00", "2026-12-23T02:30:00Z", "2026-12-23T11:30:00+09:00"])
def test_iso_com_fuso_e_o_instante_enviado(api, enviada):
    resposta = _publicar(api, listened_date=enviada)

    assert resposta.status_code == 201, resposta.get_json()
    assert resposta.get_json()["data"]["created_at"] == "2026-12-23T02:30:00+00:00"


@pytest.mark.parametrize("enviada", ["2026-12-22T23:30:00", "2026-12-22", "31/02/2026", "ontem"])
def test_data_sem_fuso_ou_invalida_continua_recusada(api, enviada):
    assert _publicar(api, listened_date=enviada).status_code == 400


def test_virada_do_ano_conta_em_dezembro(api, gravar, user_mock, test_db):
    gravar(VIRADA_DO_ANO)

    assert _calendario(api, 12, 2026) == {"31": 1}
    assert _calendario(api, 1, 2027) == {}
    resumo = get_monthly_summary(user_mock.id, 12, 2026, test_db.session)
    assert (resumo["total_reviews"], resumo["average_rating"]) == (1, 9.0)
    assert get_monthly_summary(user_mock.id, 1, 2027, test_db.session) is None


def test_virada_do_ano_no_titulo_do_mes(api, gravar):
    gravar(VIRADA_DO_ANO)

    def gerar(month, year):
        return api.post("/api/me/monthly-title/generate", json={"month": month, "year": year}).status_code

    assert gerar(12, 2026) == 200
    assert gerar(1, 2027) == 400


def test_wrapped_sem_mes_usa_o_mes_de_brasilia(api, gravar, relogio, test_db):
    gravar(VIRADA_DO_ANO)
    relogio(VIRADA_DO_ANO)

    resposta = api.post("/api/wrapped/generate-monthly", json={})

    assert resposta.status_code == 200, resposta.get_json()
    post = test_db.session.get(BlogPost, resposta.get_json()["data"]["post_id"])
    assert "Dezembro de 2026" in post.title


def test_limites_do_mes(api, gravar):
    gravar(datetime(2026, 4, 1, 2, 59, 59), "marco")
    gravar(datetime(2026, 4, 1, 3), "primeiro")
    gravar(datetime(2026, 5, 1, 2, 59, 59), "ultimo")
    gravar(datetime(2026, 5, 1, 3), "maio")

    assert _calendario(api, 4, 2026) == {"1": 1, "30": 1}


@pytest.mark.parametrize("month, year", [(13, 2026), (4, 99999)])
def test_mes_impossivel_continua_400(api, month, year):
    mes = {"month": month, "year": year}

    assert api.post("/api/me/monthly-title/generate", json=mes).status_code == 400
    assert api.post("/api/wrapped/generate-monthly", json=mes).status_code == 400


@pytest.mark.parametrize("agora", [datetime(2026, 12, 23, 0, 0), NOITE_22, datetime(2026, 12, 23, 2, 59)])
def test_streak_entre_21h_e_meia_noite(api, relogio, gravar, user_mock, agora):
    relogio(agora)
    gravar(NOITE_22 - timedelta(days=1), "ontem as 23h30")
    assert StatsService.calculate_and_update_streak(user_mock.id) == 1

    gravar(datetime(2026, 12, 22, 13), "hoje as 10h")
    assert StatsService.calculate_and_update_streak(user_mock.id) == 2
    assert api.get("/api/me").get_json()["data"]["current_streak"] == 2


@pytest.mark.parametrize("agora, esperada", [
    (NOITE_22, 1),                        # 22/12 23h30: a de ontem ainda mantém
    (datetime(2026, 12, 23, 3, 0), 0),    # 23/12 00h00: passou um dia inteiro sem review
])
def test_review_de_ontem_mantem_a_streak_ate_a_meia_noite(api, relogio, gravar, user_mock, test_db, agora, esperada):
    gravar(datetime(2026, 12, 21, 15))
    user_mock.current_streak = 1
    test_db.session.commit()
    relogio(agora)

    assert api.get("/api/me").get_json()["data"]["current_streak"] == esperada
    assert StatsService.calculate_and_update_streak(user_mock.id) == esperada
