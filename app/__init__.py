import os
from flask import Flask
from flask_cors import CORS
from werkzeug.middleware.proxy_fix import ProxyFix
from config import config, validar_banco_de_testes, validar_chave_jwt
from app.extensions import register_extensions
from app.errors import register_error_handlers
from app.api import register_blueprints
from app.serialization import IsoJSONProvider
from app.real_ip import RealIPMiddleware

def create_app(config_name='default'):
    if config_name is None:
        config_name = os.getenv('FLASK_CONFIG', 'default')

    if config_name == 'testing':
        validar_banco_de_testes()

    app = Flask(__name__)
    app.json = IsoJSONProvider(app)
    app.config.from_object(config[config_name])
    if config_name == 'production':
        validar_chave_jwt(app.config['JWT_SECRET_KEY'])
    CORS(app, resources={r"/api/*": {"origins": "*"}}, supports_credentials=True)

    if app.config['TRUST_X_REAL_IP']:
        app.wsgi_app = RealIPMiddleware(app.wsgi_app)
    elif app.config['TRUSTED_PROXY_COUNT']:
        # Só o IP de quem chama: o limite de login conta por ele
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=app.config['TRUSTED_PROXY_COUNT'], x_proto=0, x_host=0)

    register_extensions(app)
    register_error_handlers(app)

    from app import models

    register_blueprints(app)
    
    return app