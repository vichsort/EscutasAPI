from app.constants import TIER_THRESHOLDS


def test_distribuicao_traz_so_os_tiers_existentes(auth_client):
    distribuicao = auth_client.get('/api/users/me/stats').get_json()['data']['tier_distribution']

    assert set(distribuicao) == {t['tier'] for t in TIER_THRESHOLDS}
