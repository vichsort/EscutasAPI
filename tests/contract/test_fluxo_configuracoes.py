"""Preferências da tela de configurações (SettingsView.vue e settings_store.js)."""
import re

import pytest

from app.constants import LEGACY_SCORES
from app.utils import is_track_skippable
from tests.contract.contrato import dados_da as _dados_da

PADRAO = {
    "default_rating_mode": "numeric",
    "default_review_private": False,
    "canonical_tracks_mode": "smart",
    "default_numeric_score": 5.0,
    "default_legacy_score": 6.5,
}


def dados_da(resposta):
    """Só as preferências: a lista de termos é fixa e tem o próprio teste."""
    dados = _dados_da(resposta)
    dados.pop("ignored_track_terms", None)
    return dados


def test_conta_nova_comeca_numerica_e_publica(api):
    assert dados_da(api.get("/api/me/settings")) == PADRAO


def test_salvar_uma_preferencia_nao_mexe_na_outra(api):
    esperado = {**PADRAO, "default_review_private": True}
    assert dados_da(api.patch("/api/me/settings", json={"default_review_private": True})) == esperado

    esperado["default_rating_mode"] = "legacy"
    assert dados_da(api.patch("/api/me/settings", json={"default_rating_mode": "legacy"})) == esperado
    assert dados_da(api.get("/api/me/settings")) == esperado


@pytest.mark.parametrize("payload", [
    {"default_rating_mode": "estrelas"},
    {"default_rating_mode": None},
    {"default_review_private": None},
    {"canonical_tracks_mode": "talvez"},
    {"canonical_tracks_mode": True},
    {"canonical_tracks_mode": None},
    {"default_numeric_score": 10.5},
    {"default_numeric_score": -1},
    {"default_numeric_score": None},
    {"default_legacy_score": 5},
    {"default_legacy_score": None},
])
def test_valor_invalido_e_recusado(api, payload):
    assert api.patch("/api/me/settings", json=payload).status_code in (400, 422)
    assert dados_da(api.get("/api/me/settings")) == PADRAO


def test_preferencias_sao_de_cada_um_e_nao_aparecem_no_perfil(api, user_mock, como_outro):
    api.patch("/api/me/settings", json={"default_review_private": True})

    assert dados_da(api.get("/api/me/settings", headers=como_outro)) == PADRAO
    perfil = dados_da(api.get(f"/api/users/{user_mock.id}", headers=como_outro))
    assert not PADRAO.keys() & perfil.keys()


def test_exige_login(client, test_db):
    assert client.get("/api/me/settings").status_code == 401
    assert client.patch("/api/me/settings", json={}).status_code == 401


@pytest.mark.parametrize("mudanca", [
    {"canonical_tracks_mode": "off"},
    {"canonical_tracks_mode": "on"},
    {"default_numeric_score": 0},
    {"default_numeric_score": 7.5},
    {"default_legacy_score": 9.9},
])
def test_notas_e_faixas_iniciais_sao_salvas(api, mudanca):
    api.patch("/api/me/settings", json=mudanca)

    assert dados_da(api.get("/api/me/settings")) == {**PADRAO, **mudanca}


def test_todo_termo_mostrado_desliga_mesmo_a_faixa(api):
    termos = _dados_da(api.get("/api/me/settings"))["ignored_track_terms"]

    assert {"demo", "instrumental"} <= set(termos)
    assert [t for t in termos if not is_track_skippable(f"Faixa ({t})") or not is_track_skippable(f"Faixa - {t}")] == []


def test_notas_do_legado_sao_as_mesmas_no_front(front_src):
    codigo = (front_src / "constants" / "review_constants.js").read_text(encoding="utf-8")

    assert [float(v) for v in re.findall(r"label: .*?value: ([\d.]+)", codigo)] == LEGACY_SCORES
