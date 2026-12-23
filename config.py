import os
from datetime import timedelta
from dotenv import load_dotenv
from sqlalchemy.engine import make_url

load_dotenv()

class Config:
    """Configurações Base."""
    JWT_SECRET_KEY = os.getenv('JWT_SECRET_KEY', 'default_dev_key')
    SPOTIFY_CLIENT_ID = os.getenv('SPOTIFY_CLIENT_ID')
    SPOTIFY_CLIENT_SECRET = os.getenv('SPOTIFY_CLIENT_SECRET')
    SPOTIFY_REDIRECT_URI = os.getenv('SPOTIFY_REDIRECT_URI')
    SQLALCHEMY_DATABASE_URI = os.getenv('DATABASE_URL')
    SQLALCHEMY_ENGINE_OPTIONS = {
        # Erro do banco vai para o log, e os parâmetros do SQL levam os tokens do Spotify
        'hide_parameters': True,
        # As colunas não têm fuso: o Postgres grava a hora no fuso da sessão, e a leitura supõe UTC
        'connect_args': {'options': '-c timezone=UTC'},
    }

    # Requested data for Spotify
    # 'user-read-email' saiu: o campo email não é mais retornado em Development Mode (fev/2026)
    SPOTIFY_SCOPE = (
        'user-library-read '
        'user-read-recently-played '
        'user-read-currently-playing '
        'user-top-read '
        'playlist-modify-public'
    )

    # Cache configuration
    # Troque a versão ao mudar o formato do que é guardado (há entradas de até 7 dias)
    CACHE_KEY_PREFIX = 'escutas:v5:'
    CACHE_TYPE = 'RedisCache' if os.getenv('REDIS_URL') else 'SimpleCache'

    if os.getenv('REDIS_URL'):
        CACHE_REDIS_URL = os.getenv('REDIS_URL')
        CACHE_DEFAULT_TIMEOUT = 300
    else:
        CACHE_THRESHOLD = 1000

    # Cookie handling
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'

    # Se True, o navegador SÓ envia o cookie se tiver cadeado HTTPS.
    # Se estivermos rodando local em HTTP simples, isso precisa ser False, senão o login falha.
    SESSION_COOKIE_SECURE = False

    # Rate limiting
    RATELIMIT_STORAGE_URI = os.getenv('REDIS_URL', 'memory://')
    # Sem limite global: ele derrubava o uso normal do app (429 em qualquer rota).
    # Rotas sensíveis declaram o próprio limite com @limiter.limit(...)
    RATELIMIT_HEADERS_ENABLED = True
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(days=7)

class DevelopmentConfig(Config):
    DEBUG = True
    TESTING = False
    SESSION_COOKIE_SECURE = False

class ProductionConfig(Config):
    DEBUG = False
    TESTING = False
    SESSION_COOKIE_SECURE = True 
    SESSION_REFRESH_EACH_REQUEST = True

class TestingConfig(Config):
    """Só para o pytest. Não usa nada do banco nem do Redis de desenvolvimento."""
    TESTING = True
    SECRET_KEY = 'test-key-muito-secreta'
    # Sem fallback para DATABASE_URL: os testes apagam as tabelas
    SQLALCHEMY_DATABASE_URI = os.getenv('TEST_DATABASE_URL')
    # Os testes chamam cache.clear()
    CACHE_TYPE = 'SimpleCache'
    CACHE_THRESHOLD = 1000
    RATELIMIT_STORAGE_URI = 'memory://'

COMO_RODAR_OS_TESTES = (
    'Suba um Postgres descartável e aponte TEST_DATABASE_URL para ele:\n'
    '  docker run -d --rm --name escutas-test-pg -e POSTGRES_PASSWORD=t '
    '-e POSTGRES_DB=escutas_test -p 55432:5432 postgres:16-alpine\n'
    '  TEST_DATABASE_URL=postgresql://postgres:t@localhost:55432/escutas_test python -m pytest'
)

def _banco(url):
    """Servidor, porta e nome do banco, ignorando driver e credenciais."""
    url = make_url(url)
    host = url.host or url.query.get('host') or 'localhost'
    if host in ('127.0.0.1', '::1'):
        host = 'localhost'
    return host, url.port or 5432, url.database or url.username

def validar_banco_de_testes():
    """Levanta RuntimeError se os testes não tiverem um banco só deles."""
    teste = os.getenv('TEST_DATABASE_URL')
    if not teste:
        raise RuntimeError(f'TEST_DATABASE_URL não definida. {COMO_RODAR_OS_TESTES}')

    dev = os.getenv('DATABASE_URL')
    if dev and _banco(teste) == _banco(dev):
        raise RuntimeError(
            'TEST_DATABASE_URL aponta para o mesmo banco que DATABASE_URL, '
            f'e os testes apagam as tabelas. {COMO_RODAR_OS_TESTES}'
        )

config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': DevelopmentConfig
}