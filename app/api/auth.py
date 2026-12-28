from flask import Blueprint, current_app, request, jsonify
from flask_limiter.util import get_remote_address
from app.extensions import limiter
from app.services import AuthService, SpotifyService
from app.utils import success_response
from app.exceptions import AuthenticationError
from app.schemas import UserPublic 

auth_bp = Blueprint('auth', __name__, url_prefix='/api/auth')

@auth_bp.route('/spotify-url', methods=['GET'])
def get_spotify_url():
    """
    Gera a URL para o botão do Frontend. O Spotify devolve o `state` na volta, e o front confere
    se é o mesmo: sem isso, um link pronto faria a pessoa entrar na conta de outra.
    """
    redirect_uri = request.args.get('redirect_uri', "http://127.0.0.1:5173/auth/callback")

    sp_oauth = SpotifyService.get_oauth_object(redirect_uri=redirect_uri)
    auth_url = sp_oauth.get_authorize_url(state=request.args.get('state'))
    
    return jsonify({"url": auth_url})

@auth_bp.route('/callback', methods=['GET'])
@limiter.limit("20 per minute", key_func=get_remote_address)
def callback():
    """
    Recebe code -> Chama Service -> Retorna JWT e UserDTO
    """
    code = request.args.get('code')
    
    # O front deve mandar a redirect_uri que usou, ou usamos a padrão
    # O Spotify exige que seja EXATAMENTE a mesma usada para gerar a URL

    # Nota para o Frontend: Quando o seu Front-end fizer a requisição POST/GET para o /api/auth/callback, 
    # passar o parâmetro de volta 
    # (ex: /api/auth/callback?code=123&redirect_uri=https://[seu-ngrok]/auth/callback), 
    # senão ele vai cair no 127.0.0.1 padrão e falhar.
    redirect_uri = request.args.get('redirect_uri', "http://127.0.0.1:5173/auth/callback")

    if not code:
        raise AuthenticationError("Código de autorização não fornecido.")

    try:
        user, api_token = AuthService.execute_login(code, redirect_uri)
        user_dto = UserPublic.model_validate(user).model_dump(mode='json')

        return success_response(
            data={
                "access_token": api_token,
                "user": user_dto
            },
            message="Login realizado com sucesso!"
        )

    except ValueError as e:
        raise AuthenticationError(str(e))
    except Exception:
        current_app.logger.exception("[auth] falha no login")
        raise AuthenticationError("Falha interna na autenticação.")