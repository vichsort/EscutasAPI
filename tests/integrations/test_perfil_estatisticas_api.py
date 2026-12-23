import pytest

from app.constants import TIER_THRESHOLDS


def test_distribuicao_traz_so_os_tiers_existentes(auth_client):
    distribuicao = auth_client.get('/api/users/me/stats').get_json()['data']['tier_distribution']

    assert set(distribuicao) == {t['tier'] for t in TIER_THRESHOLDS}


@pytest.mark.parametrize('rota', [
    '', '/reviews', '/calendar?month=4&year=2026', '/platinums', '/stats',
    '/monthly-title?month=4&year=2026',
])
def test_id_que_nao_e_uuid_devolve_404_em_todas_as_rotas(auth_client, rota):
    assert auth_client.get(f'/api/users/nao-e-uuid{rota}').status_code == 404


@pytest.mark.parametrize('rota', ['', '/stats'])
def test_me_e_uuid_continuam_funcionando(auth_client, user_mock, rota):
    assert auth_client.get(f'/api/users/ME{rota}').status_code == 200
    assert auth_client.get(f'/api/users/{str(user_mock.id).upper()}{rota}').status_code == 200
