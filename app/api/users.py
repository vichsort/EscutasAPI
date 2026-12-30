from flask import Blueprint, request
from pydantic import ValidationError
from app.utils import success_response, require_auth, paginated_response, resolve_target_user 
from app.extensions import db
from app.models import User, UserPlatinum
from app.services import BlogService, CompatibilityService, DuelService, UserService, ReviewService, StatsService, MetaService
from app.schemas import PlatinumTrophyOutput, UserStatsOutput
from app.schemas.review import CalendarQuery, ReviewHistoryQuery
from app.exceptions import BusinessRuleError, ResourceNotFoundError

users_bp = Blueprint('users', __name__, url_prefix='/api/users')

@users_bp.route('/search', methods=['GET'])
@require_auth
def search_users(current_user):
    """Busca usuários por nome ou ID do Spotify."""
    query = request.args.get('q')
    
    if not query or len(query) < 2:
        raise BusinessRuleError("Digite pelo menos 2 caracteres para buscar.")
    
    results = UserService.search_users(query)
    data = [user.model_dump(mode='json') for user in results]
    
    return success_response(
        data=data,
        message=f"Encontrados {len(results)} usuários."
    )

@users_bp.route('/<string:user_param>', methods=['GET'])
@require_auth
def get_profile(current_user, user_param):
    """Pega dados públicos de um perfil ou do próprio usuário ('me')."""
    target_id, req_user_id = resolve_target_user(user_param, current_user)
    
    user = UserService.get_user_profile(target_id, request_user_id=req_user_id)
    if not user:
        raise ResourceNotFoundError("Usuário")
        
    return success_response(data=user.model_dump(mode='json'))

@users_bp.route('/<string:user_param>/reviews', methods=['GET'])
@require_auth
def get_user_reviews(current_user, user_param):
    """Histórico de reviews (Paginação e Filtros)."""
    target_id, req_user_id = resolve_target_user(user_param, current_user)

    # O Pydantic engole o request.args e valida tudo! Adeus try/except.
    try:
        query_data = ReviewHistoryQuery.model_validate(request.args.to_dict())
    except ValidationError as e:
        raise BusinessRuleError(f"Parâmetros de busca inválidos.")

    # Passamos os filtros limpinhos pro Service
    pagination = ReviewService.get_reviews(
        user_id=target_id,
        page=query_data.page,
        per_page=query_data.per_page,
        filters=query_data.model_dump(exclude={'page', 'per_page'}, exclude_none=True),
        request_user_id=req_user_id
    )
    
    # O Service já formatou os itens, o Controller só entrega!
    return paginated_response(pagination, message="Histórico recuperado com sucesso.")

@users_bp.route('/<string:user_param>/calendar', methods=['GET'])
@require_auth
def get_user_calendar(current_user, user_param):
    """Retorna o calendário de reviews."""
    target_id, req_user_id = resolve_target_user(user_param, current_user)

    try:
        query_data = CalendarQuery.model_validate(request.args.to_dict())
    except ValidationError:
        raise BusinessRuleError("Parâmetros 'month' e 'year' são obrigatórios e devem ser válidos.")

    # O Service devolve o JSON perfeitamente montado
    calendar_json = ReviewService.get_calendar_data(
        user_id=target_id, 
        month=query_data.month, 
        year=query_data.year, 
        request_user_id=req_user_id
    )
    
    return success_response(data=calendar_json)

@users_bp.route('/<string:user_param>/platinums', methods=['GET'])
@require_auth
def get_user_platinums(current_user, user_param):
    """Retorna dados de platina do usuário referenciado."""
    target_id, _ = resolve_target_user(user_param, current_user)
    data = UserService.get_user_platinums(target_id)
    return success_response(
        data=data,
        message=f"Foram encontradas {len(data)} platinas."
    )

@users_bp.route('/<string:user_param>/posts', methods=['GET'])
@require_auth
def get_user_posts(current_user, user_param):
    """Posts publicados do usuário. Os rascunhos do dono ficam em /api/blog/my-posts."""
    target_id, _ = resolve_target_user(user_param, current_user)
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)

    data = BlogService.list_published_by_user(target_id, page, per_page)

    return success_response(data=data.model_dump(mode='json'), message="Posts listados com sucesso.")

@users_bp.route('/<string:user_param>/stats', methods=['GET'])
@require_auth
def get_user_stats(current_user, user_param):
    """Retorna as estatísticas para os gráficos de perfil."""
    target_id, req_user_id = resolve_target_user(user_param, current_user)

    raw_stats = StatsService.get_user_stats(target_id, request_user_id=req_user_id)
    data = UserStatsOutput.model_validate(raw_stats).model_dump(mode='json')
    
    return success_response(data=data, message="Estatísticas calculadas com sucesso.")

@users_bp.route('/<string:user_param>/compatibility', methods=['GET'])
@require_auth
def get_compatibility(current_user, user_param):
    """Compatibilidade entre quem pede e o dono do perfil. Nula no próprio perfil ou sem álbum em comum."""
    target_id, req_user_id = resolve_target_user(user_param, current_user)
    if not db.session.get(User, target_id):
        raise ResourceNotFoundError("Usuário")

    result = None if target_id == req_user_id else CompatibilityService.get_compatibility(req_user_id, target_id)

    return success_response(data=result.model_dump(mode='json') if result else None)

@users_bp.route('/<string:user_param>/score-duel', methods=['GET'])
@require_auth
def get_score_duel(current_user, user_param):
    """Sorteia uma partida do x1 de notas. Vazia no próprio perfil ou sem álbum em comum."""
    target_id, req_user_id = resolve_target_user(user_param, current_user)
    if not db.session.get(User, target_id):
        raise ResourceNotFoundError("Usuário")

    rounds = [] if target_id == req_user_id else DuelService.get_score_rounds(req_user_id, target_id)

    return success_response(data=[duel_round.model_dump(mode='json') for duel_round in rounds])

@users_bp.route('/<string:user_param>/platinum-duel', methods=['GET'])
@require_auth
def get_platinum_duel(current_user, user_param):
    """Sorteia uma partida do x1 de platinas. Vazia no próprio perfil ou sem artista em comum."""
    target_id, req_user_id = resolve_target_user(user_param, current_user)
    if not db.session.get(User, target_id):
        raise ResourceNotFoundError("Usuário")

    rounds = [] if target_id == req_user_id else DuelService.get_platinum_rounds(req_user_id, target_id)

    return success_response(data=[duel_round.model_dump(mode='json') for duel_round in rounds])

@users_bp.route('/<string:user_param>/monthly-title', methods=['GET'])
@require_auth
def get_monthly_title(current_user, user_param):
    """Busca o título do mês do usuário."""
    target_id, _ = resolve_target_user(user_param, current_user)

    try:
        query_data = CalendarQuery.model_validate(request.args.to_dict())
    except ValidationError:
        raise BusinessRuleError("Parâmetros 'month' e 'year' são inválidos.")

    title = MetaService.get_monthly_title(target_id, query_data.month, query_data.year)
    
    return success_response(
        data={"month": query_data.month, "year": query_data.year, "title": title},
        message="Título recuperado." if title else "Nenhum título para este mês."
    )