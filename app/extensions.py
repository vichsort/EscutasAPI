from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_caching import Cache
from flask_jwt_extended import JWTManager, get_jwt_identity, verify_jwt_in_request
from flask_jwt_extended.exceptions import JWTExtendedException
from jwt.exceptions import PyJWTError

def rate_limit_key():
    """Conta por usuário nas rotas autenticadas e por IP nas demais."""
    try:
        verify_jwt_in_request(optional=True)
        user_id = get_jwt_identity()
    except (JWTExtendedException, PyJWTError):
        user_id = None

    return f"user:{user_id}" if user_id else f"ip:{get_remote_address()}"

db = SQLAlchemy()
migrate = Migrate()
limiter = Limiter(key_func=rate_limit_key)
cache = Cache()
jwt = JWTManager()

def register_extensions(app):
    """Inicializa todas as extensões do Flask."""
    db.init_app(app)
    migrate.init_app(app, db)
    limiter.init_app(app)
    cache.init_app(app)
    jwt.init_app(app)