from flask import Blueprint, request
from pydantic import ValidationError
from app.utils import success_response, require_auth, ensure_spotify_token
from app.extensions import limiter
from app.schemas import AccountDelete, AccountOutput, AccountUpdate, CalendarQuery, UserSettingsOutput, UserSettingsUpdate
from app.services import AccountService, SpotifyService, MetaService, StatsService, UserService
from app.exceptions import BusinessRuleError

me_bp = Blueprint('me', __name__, url_prefix='/api/me')

def _month_payload():
    """O corpo da requisição e o mês dele, já validado."""
    payload = request.json
    if not isinstance(payload, dict):
        raise BusinessRuleError("Envie um objeto JSON.")
    try:
        query = CalendarQuery(month=payload.get('month'), year=payload.get('year'))
    except ValidationError:
        raise BusinessRuleError("Parâmetros 'month' e 'year' são obrigatórios e devem ser válidos.")
    return payload, query.month, query.year

@me_bp.route('', methods=['GET'])
@require_auth
@ensure_spotify_token
def get_my_profile(current_user):
    """
    Retorna os dados do próprio usuário logado.
    """
    from app.schemas import UserProfile
    profile = UserProfile.model_validate(current_user)
    return success_response(
        data=profile.model_dump(mode='json'),
        message="Perfil recuperado com sucesso."
    )

@me_bp.route('/settings', methods=['GET'])
@require_auth
def get_settings(current_user):
    """Preferências do próprio usuário."""
    return success_response(
        data=UserSettingsOutput.model_validate(current_user).model_dump(mode='json'),
        message="Preferências recuperadas."
    )

@me_bp.route('/settings', methods=['PATCH'])
@require_auth
def update_settings(current_user):
    """
    Altera só as preferências enviadas.
    Payload: {"default_rating_mode": "legacy", "default_review_private": true}
    """
    payload = UserSettingsUpdate.model_validate(request.json)
    settings = UserService.update_settings(current_user, payload)
    return success_response(data=settings.model_dump(mode='json'), message="Preferências salvas.")

@me_bp.route('/now-playing', methods=['GET'])
@require_auth
@ensure_spotify_token
def get_now_playing(current_user):
    """
    Retorna o que o usuário está ouvindo agora no Spotify.
    """
    now_playing = SpotifyService.get_now_playing(current_user)
    
    # Se existir, convertemos para dicionário. Se não, devolvemos None.
    data = now_playing.model_dump(mode='json') if now_playing else None
    
    return success_response(
        data=data,
        message="Encontrada a música atual."
    )

@me_bp.route('/suggestions', methods=['GET'])
@require_auth
@ensure_spotify_token
def get_suggestions(current_user):
    """
    Retorna recomendações personalizadas do Spotify para o usuário.
    """
    suggestions = SpotifyService.get_suggestions(current_user)
    
    # Convertemos CADA objeto da lista para dicionário
    data = [s.model_dump(mode='json') for s in suggestions]
    
    return success_response(
        data=data,
        message="Sugestões recuperadas."
    )

@me_bp.route('/suggestions/platinums', methods=['GET'])
@require_auth
@ensure_spotify_token
def get_platinum_suggestions(current_user):
    """Sugere álbuns que faltam para platinar nos artistas favoritos."""
    data = StatsService.get_platinum_focus(current_user)
    return success_response(data=data, message="Sugestões de platina recuperadas.")

@me_bp.route('/monthly-title', methods=['POST'])
@require_auth
def set_monthly_title(current_user):
    """
    Define ou atualiza o título de um mês específico.
    Payload esperado: {"month": 5, "year": 2026, "title": "A Fase do Jazz"}
    """
    payload, month, year = _month_payload()
    title = payload.get('title')
    if title is None:
        raise BusinessRuleError("O parâmetro 'title' é obrigatório no JSON.")

    meta = MetaService.set_monthly_title(current_user.id, month, year, str(title).strip())
    
    return success_response(
        data=meta.to_dict(),
        message="Título do mês atualizado com sucesso!"
    )

@me_bp.route('/monthly-title/generate', methods=['POST'])
@require_auth
def generate_my_title(current_user):
    """
    Sorteia uma sugestão de título para o mês, sem gravar: para gravar, POST /monthly-title.
    Payload: {"month": 5, "year": 2026, "previous": "fone e café"}; previous, opcional, é o título a não repetir.
    """
    payload, month, year = _month_payload()

    title = MetaService.suggest_monthly_title(
        user_id=current_user.id,
        month=month,
        year=year,
        previous=payload.get('previous')
    )

    return success_response(
        data={"month": month, "year": year, "title": title},
        message="Título sorteado."
    )

@me_bp.route('/account', methods=['GET'])
@require_auth
def get_account(current_user):
    """Nome de exibição e o que a tela pede para excluir a conta."""
    return success_response(
        data=AccountOutput.model_validate(current_user).model_dump(mode='json'),
        message="Conta recuperada."
    )

@me_bp.route('/account', methods=['PATCH'])
@require_auth
def update_account(current_user):
    """Payload: {"custom_display_name": "Nome"}; vazio ou null volta a usar o nome do Spotify."""
    payload = AccountUpdate.model_validate(request.json)
    account = AccountService.update_display_name(current_user, payload.custom_display_name)
    return success_response(data=account.model_dump(mode='json'), message="Nome salvo.")

@me_bp.route('/account/export', methods=['GET'])
@require_auth
@limiter.limit("10 per hour")
def export_account(current_user):
    """Tudo o que o usuário guardou no Escutas, para baixar em JSON."""
    return success_response(data=AccountService.export_data(current_user), message="Dados exportados.")

@me_bp.route('/account', methods=['DELETE'])
@require_auth
@limiter.limit("10 per hour")
def delete_account(current_user):
    """
    Apaga a conta e tudo o que é dela, sem volta.
    Payload: {"confirmation": "nome exibido"}, ou o spotify_id se a conta não tem nome.
    """
    payload = AccountDelete.model_validate(request.json)
    AccountService.delete_account(current_user, payload.confirmation)
    return success_response(message="Conta excluída.")
