import os
from datetime import timedelta
from dotenv import load_dotenv
from sqlalchemy.engine import make_url

load_dotenv()

def _proxy_count():
    value = os.getenv('TRUSTED_PROXY_COUNT') or '0'
    if not value.isdecimal():
        raise RuntimeError('TRUSTED_PROXY_COUNT deve ser um número inteiro, 0 ou maior.')
    return int(value)

class Config:
    """Configurações Base."""
    # Só para desenvolvimento: em produção a API não sobe com ela (ver validar_chave_jwt)
    DEFAULT_JWT_SECRET_KEY = 'default_dev_key'
    JWT_SECRET_KEY = os.getenv('JWT_SECRET_KEY') or DEFAULT_JWT_SECRET_KEY
    SPOTIFY_CLIENT_ID = os.getenv('SPOTIFY_CLIENT_ID')
    SPOTIFY_CLIENT_SECRET = os.getenv('SPOTIFY_CLIENT_SECRET')
    SPOTIFY_REDIRECT_URI = os.getenv('SPOTIFY_REDIRECT_URI')
    SQLALCHEMY_DATABASE_URI = os.getenv('DATABASE_URL')
    SQLALCHEMY_ENGINE_OPTIONS = {
        # Erro do banco vai para o log, e os parâmetros do SQL levam os tokens do Spotify
        'hide_parameters': True,
        # O banco pode fechar conexões paradas (o Neon hiberna): testa a conexão antes de usar
        'pool_pre_ping': True,
        # As colunas não têm fuso: o Postgres grava a hora no fuso da sessão, e a leitura supõe UTC
        'connect_args': {'options': '-c timezone=UTC'},
    }
    # Para PgBouncer que recusa o parâmetro 'options': ele deixa de ser enviado, e o fuso UTC
    # passa a ser definido no começo de cada transação (ver app/extensions.py)
    DATABASE_DISABLE_OPTIONS = os.getenv('DATABASE_DISABLE_OPTIONS', '').strip().lower() in ('1', 'true')

    # Quantos proxies ficam na frente da API. Com 0, o X-Forwarded-For é ignorado. Um número maior
    # que o real deixa o cliente forjar o próprio IP e fugir do limite de login
    TRUSTED_PROXY_COUNT = _proxy_count()

    # Para o Railway, que informa o IP de quem chama no X-Real-IP; tem prioridade sobre a opção acima.
    # Sem um proxy que defina esse cabeçalho, ligar isto deixa o cliente forjar o próprio IP
    TRUST_X_REAL_IP = os.getenv('TRUST_X_REAL_IP', '').strip().lower() in ('1', 'true')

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
    CACHE_KEY_PREFIX = 'escutas:v6:'
    CACHE_TYPE = 'RedisCache' if os.getenv('REDIS_URL') else 'SimpleCache'

    if os.getenv('REDIS_URL'):
        CACHE_REDIS_URL = os.getenv('REDIS_URL')
        CACHE_DEFAULT_TIMEOUT = 300
    else:
        CACHE_THRESHOLD = 1000

    # Corpo máximo de uma requisição. O maior conteúdo aceito é o post do blog
    MAX_CONTENT_LENGTH = 2 * 1024 * 1024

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
    JWT_SECRET_KEY = 'chave-so-dos-testes-com-mais-de-32-caracteres'
    # Sem fallback para DATABASE_URL: os testes apagam as tabelas
    SQLALCHEMY_DATABASE_URI = os.getenv('TEST_DATABASE_URL')
    # Os testes chamam cache.clear()
    CACHE_TYPE = 'SimpleCache'
    CACHE_THRESHOLD = 1000
    RATELIMIT_STORAGE_URI = 'memory://'
    TRUSTED_PROXY_COUNT = 0
    TRUST_X_REAL_IP = False
    DATABASE_DISABLE_OPTIONS = False

JWT_SECRET_MIN_LENGTH = 32

def validar_chave_jwt(chave):
    """Levanta RuntimeError se a chave não servir para produção: com ela, qualquer um entra em qualquer conta."""
    if not chave or chave == Config.DEFAULT_JWT_SECRET_KEY or len(chave) < JWT_SECRET_MIN_LENGTH:
        raise RuntimeError(
            f'JWT_SECRET_KEY precisa ter pelo menos {JWT_SECRET_MIN_LENGTH} caracteres em produção. '
            'Para gerar uma: python -c "import secrets; print(secrets.token_urlsafe(48))"'
        )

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