from flask import Blueprint, request
from app.constants import MESES
from app.extensions import limiter
from app.services import WrappedService
from app.schemas import CalendarQuery, WrappedInput
from app.utils import success_response, require_auth, ensure_spotify_token

wrapped_bp = Blueprint('wrapped', __name__, url_prefix='/api/wrapped')

@wrapped_bp.route('/monthly', methods=['GET'])
@require_auth
def get_monthly_wrapped(current_user):
    """O que já foi gerado para o mês (?month=4&year=2026). Não consulta o Spotify."""
    query = CalendarQuery.model_validate(request.args.to_dict())
    wrapped = WrappedService.get_wrapped(current_user.id, query.month, query.year)

    return success_response(data=wrapped.model_dump(mode='json'), message="Wrapped recuperado com sucesso.")

@wrapped_bp.route('/generate-monthly', methods=['POST'])
@limiter.limit("5 per minute")
@require_auth
@ensure_spotify_token
def generate_monthly_wrapped(current_user):
    """
    Gera o Wrapped mensal do usuário logado: 
    Cria a playlist no Spotify e salva um rascunho no Blog.
    Gerar de novo o mesmo mês atualiza os dois, sem tocar no texto que o usuário editou ou publicou.
    
    Espera um JSON: {"month": 4, "year": 2026}. Sem ele, vale o mês atual.
    """
    # silent: JSON malformado vira None e é recusado na validação, em vez de valer como "sem mês"
    body = request.get_json(force=True, silent=True) if request.get_data() else {}
    data = WrappedInput.model_validate(body)

    result = WrappedService.generate_wrapped(current_user.id, data.month, data.year)

    return success_response(
        data=result.model_dump(mode='json'),
        message=f"Wrapped de {MESES[data.month]} de {data.year} gerado com sucesso!"
    )
