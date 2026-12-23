"""Gerar o wrapped do mês pelo calendário (CalendarActions.vue)."""
import re

import pytest

from tests.contract.contrato import assert_contrato, assert_iso_datetime, dados_da

MES = {"month": 4, "year": 2026}

# A mesma forma antes e depois de gerar
WRAPPED = {
    "month": int,
    "year": int,
    "is_generating": bool,
    "generated_at": assert_iso_datetime,
    "playlist_url": str,
    "playlist_status": str,
}


@pytest.fixture
def gerar_wrapped(api):
    return lambda: api.post("/api/wrapped/generate-monthly", json=MES)


def test_wrapped_antes_e_depois_de_gerar(gerar_wrapped, criar_review, api):
    criar_review(listened_date="15/04/2026")

    antes = dados_da(api.get("/api/wrapped/monthly", query_string=MES))
    assert_contrato(antes, {**dict.fromkeys(WRAPPED, lambda valor: None), **dict(month=int, year=int, is_generating=bool)})
    assert antes["generated_at"] is None

    assert_contrato(dados_da(gerar_wrapped()), WRAPPED)
    assert_contrato(dados_da(api.get("/api/wrapped/monthly", query_string=MES)), WRAPPED)


def test_wrapped_com_album_customizado(gerar_wrapped, criar_review):
    criar_review(album_id="custom:123e4567-e89b-12d3-a456-426614174000", nota=10.0, listened_date="15/04/2026")
    criar_review(album_id="alb1", nota=8.0, listened_date="16/04/2026")

    assert gerar_wrapped().status_code == 200


def test_calendario_tem_o_que_a_imagem_usa(criar_review, api):
    # CalendarExportCard.vue tira as privadas e mostra a capa de maior nota do dia
    criar_review(listened_date="15/04/2026")

    calendario = dados_da(api.get("/api/users/me/calendar", query_string=MES))

    assert_contrato(calendario["15"][0], {"is_private": bool, "average_score": float, "cover_url": str})


def test_situacoes_da_playlist_que_o_calendario_trata(front_src):
    # Situação nova na API sem texto na tela ficaria sem explicação
    from app.models.monthly_wrapped import PLAYLIST_STATUSES

    codigo = (front_src / "constants" / "wrapped_constants.js").read_text(encoding="utf-8")

    assert not [valor for valor in PLAYLIST_STATUSES if not re.search(rf"\b{valor}\b", codigo)]
