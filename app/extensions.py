from sqlalchemy import event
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

def _init_db(app):
    if not app.config['DATABASE_DISABLE_OPTIONS']:
        db.init_app(app)
        return

    options = dict(app.config['SQLALCHEMY_ENGINE_OPTIONS'])
    options['connect_args'] = {k: v for k, v in options.get('connect_args', {}).items() if k != 'options'}
    app.config['SQLALCHEMY_ENGINE_OPTIONS'] = options
    db.init_app(app)

    # Por transação, e não por conexão: o PgBouncer pode trocar a conexão do banco entre uma e outra
    with app.app_context():
        event.listen(db.engine, 'begin', lambda conn: conn.exec_driver_sql("SET LOCAL timezone TO 'UTC'"))

def register_extensions(app):
    """Inicializa todas as extensões do Flask."""
    _init_db(app)
    migrate.init_app(app, db)
    limiter.init_app(app)
    cache.init_app(app)
    jwt.init_app(app)