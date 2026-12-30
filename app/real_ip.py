from ipaddress import ip_address

class RealIPMiddleware:
    """Usa o X-Real-IP como IP de quem chama. Ausente ou inválido, fica o IP da conexão."""

    def __init__(self, wsgi_app):
        self.wsgi_app = wsgi_app

    def __call__(self, environ, start_response):
        try:
            environ['REMOTE_ADDR'] = str(ip_address(environ.get('HTTP_X_REAL_IP', '').strip()))
        except ValueError:
            pass
        return self.wsgi_app(environ, start_response)
