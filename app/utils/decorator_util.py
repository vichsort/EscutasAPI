from app.extensions import db
from functools import wraps
from flask import current_app
from flask_jwt_extended import verify_jwt_in_request, get_jwt_identity
from app.models import User
from app.exceptions import AuthenticationError, SpotifyAPIError

def require_auth(f):
    """
    Decorator para proteger rotas.
    Verifica se o usuário tem token atualizado para seguir
    para as rotas protegidas.
    """
    @wraps(f)
    def decorated(*args, **kwargs):
        try:
            verify_jwt_in_request()
            user_id = get_jwt_identity()
        except Exception:
            raise AuthenticationError("Token inválido ou expirado.")

        current_user = db.session.get(User, user_id)
        if not current_user:
            # Conta excluída: o token ainda não venceu, mas a sessão acabou
            raise AuthenticationError("Sua conta não existe mais. Entre de novo para criar outra.")

        return f(current_user, *args, **kwargs)
    return decorated

def ensure_spotify_token(f):
    """
    Decorator para proteger rotas.
    Garante que o token do spotify do usuário esteja 
    atualizado antes de acessar a rota, levando pra
    um refresh forçado se avaliado. Álbum customizado
    não existe no Spotify: a rota segue sem renovar.
    """
    @wraps(f)
    def decorated(*args, **kwargs):
        current_user = args[0] if args else kwargs.get('current_user')
        is_custom = str(kwargs.get('spotify_id', '')).startswith('custom:')
        if current_user and not is_custom:
            from app.services.spotify_service import SpotifyService
            SpotifyService.maybe_refresh_token(current_user)
        return f(*args, **kwargs)
    return decorated

def try_refresh_spotify_token(f):
    """
    Como o ensure_spotify_token, para rotas em que o Spotify é só enriquecimento:
    se a renovação falhar, a requisição segue mesmo assim.
    """
    @wraps(f)
    def decorated(current_user, *args, **kwargs):
        from app.services.spotify_service import SpotifyService
        try:
            SpotifyService.maybe_refresh_token(current_user)
        except (AuthenticationError, SpotifyAPIError) as e:
            db.session.rollback()
            current_app.logger.warning(f"[spotify_refresh] seguindo sem renovar o token: {e.message}")
        return f(current_user, *args, **kwargs)
    return decorated
