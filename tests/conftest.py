import pytest
from flask_jwt_extended import create_access_token
from unittest.mock import patch, MagicMock
from app import create_app
from app.extensions import db
from app.models.user import User
from config import validar_banco_de_testes

def pytest_configure():
    """Para antes de qualquer conexão se não houver um banco só para os testes."""
    try:
        validar_banco_de_testes()
    except RuntimeError as erro:
        pytest.exit(str(erro), returncode=pytest.ExitCode.USAGE_ERROR)

@pytest.fixture(scope='module')
def app():
    """Cria a instância do App com a config de testes (Postgres de TEST_DATABASE_URL)."""
    app = create_app('testing')

    with app.app_context():
        yield app

@pytest.fixture(scope='function')
def test_db(app):
    """Cria um banco limpo e as tabelas para cada teste."""
    db.create_all()
    yield db
    db.session.remove()
    db.drop_all()

@pytest.fixture(scope='function')
def client(app):
    """Cliente HTTP para simular requisições."""
    return app.test_client()

@pytest.fixture(scope='function')
def user_mock(test_db):
    """Cria um utilizador de teste na base de dados."""
    user = User(
        spotify_id="tracie_test",
        display_name="Tracie Tester",
        access_token="fake_token",
        refresh_token="fake_refresh"
    )
    test_db.session.add(user)
    test_db.session.commit()
    return user

@pytest.fixture(scope='function')
def auth_client(client, app, user_mock):
    """
    Cliente que simula um utilizador autenticado gerando um JWT real.
    """
    with app.app_context():
        # Cria um token criptografado de verdade usando a SECRET_KEY de teste.
        # O identity precisa ser o ID do mock em string, pois é o que o get_jwt_identity() vai ler!
        valid_token = create_access_token(identity=str(user_mock.id))

    # Injeta o Bearer Token VERDADEIRO nos Headers do cliente de teste
    client.environ_base['HTTP_AUTHORIZATION'] = f"Bearer {valid_token}"
    
    return client

@pytest.fixture
def um_voto_decide(monkeypatch):
    """Para testar o efeito da curadoria sem criar vários eleitores. O limite real tem teste próprio."""
    monkeypatch.setattr('app.services.curation_service.CURATION_THRESHOLD', 1)

@pytest.fixture(scope='function', autouse=True)
def mock_spotify():
    """
    O 'Dublê' do Spotify. 
    O 'autouse=True' garante que NENHUM teste tentará ligar-se ao Spotify real.
    """
    with patch('app.services.spotify_service.SpotifyService.get_client') as mocked_get:
        # Criamos um cliente Spotify falso que não faz nada mas aceita chamadas
        fake_sp = MagicMock()
        mocked_get.return_value = fake_sp
        yield mocked_get