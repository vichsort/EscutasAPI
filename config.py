import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()

class Config:
    """Configurações Base."""
    JWT_SECRET_KEY = os.getenv('JWT_SECRET_KEY', 'default_dev_key')
    SPOTIFY_CLIENT_ID = os.getenv('SPOTIFY_CLIENT_ID')
    SPOTIFY_CLIENT_SECRET = os.getenv('SPOTIFY_CLIENT_SECRET')
    SPOTIFY_REDIRECT_URI = os.getenv('SPOTIFY_REDIRECT_URI')
    SQLALCHEMY_DATABASE_URI = os.getenv('DATABASE_URL')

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

config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig
}