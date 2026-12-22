import pytest
from flask_jwt_extended import create_access_token

from app.extensions import limiter
from app.models.user import User


@pytest.fixture(autouse=True)
def limites_zerados(app):
    """Os contadores do limiter persistem entre testes do mesmo processo."""
    limiter.reset()
    yield
    limiter.reset()


def _headers(user):
    return {"Authorization": f"Bearer {create_access_token(identity=str(user.id))}"}


def _status_ao_criar_review(client, headers):
    # Payload inválido de propósito: o limite é contado antes da validação,
    # então 429 indica bloqueio e 4xx de validação indica que a rota foi alcançada.
    return client.post("/api/reviews", json={}, headers=headers).status_code


def test_rota_comum_aceita_mais_de_200_requisicoes(auth_client):
    # Acima dos antigos limites globais: 50 por hora e 200 por dia
    status = {auth_client.get("/api/users/me/reviews").status_code for _ in range(210)}

    assert status == {200}


def test_criar_review_continua_limitado_a_5_por_minuto(client, user_mock):
    headers = _headers(user_mock)

    status = [_status_ao_criar_review(client, headers) for _ in range(6)]

    assert 429 not in status[:5]
    assert status[5] == 429


def test_limite_de_review_e_por_usuario_e_nao_por_ip(client, test_db, user_mock):
    outro = User(
        spotify_id="outro_user",
        display_name="Outro",
        access_token="fake_token",
        refresh_token="fake_refresh",
    )
    test_db.session.add(outro)
    test_db.session.commit()

    for _ in range(6):
        ultimo_status = _status_ao_criar_review(client, _headers(user_mock))
    assert ultimo_status == 429

    # Mesmo IP, usuário diferente: cota própria
    assert _status_ao_criar_review(client, _headers(outro)) != 429


# As requisições abaixo são inválidas de propósito (sem code, sem termo, sem corpo):
# contam no limite, mas param antes de chamar o Spotify ou gravar no banco.
ROTAS_LIMITADAS_POR_USUARIO = [
    ("GET", "/api/search", 60),
    ("GET", "/api/albums/search", 60),
    ("GET", "/api/artists/search", 60),
    ("POST", "/api/interactions/comment", 30),
    ("POST", "/api/interactions/vote", 30),
]


@pytest.mark.parametrize("metodo, rota, limite", ROTAS_LIMITADAS_POR_USUARIO)
def test_rota_sensivel_e_limitada_por_minuto(client, user_mock, metodo, rota, limite):
    headers = _headers(user_mock)
    corpo = {"json": {}} if metodo == "POST" else {}

    status = [
        client.open(rota, method=metodo, headers=headers, **corpo).status_code
        for _ in range(limite + 1)
    ]

    assert 429 not in status[:limite]
    assert status[limite] == 429


def test_login_e_limitado_a_20_por_minuto_por_ip(client, user_mock):
    status = [client.get("/api/auth/callback").status_code for _ in range(21)]

    assert 429 not in status[:20]
    assert status[20] == 429

    # Um token válido no header não dá cota nova: o login conta sempre por IP
    assert client.get("/api/auth/callback", headers=_headers(user_mock)).status_code == 429

    outro_ip = {"REMOTE_ADDR": "10.0.0.2"}
    assert client.get("/api/auth/callback", environ_overrides=outro_ip).status_code != 429
