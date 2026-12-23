from flask import Blueprint, request
from app.utils import success_response, require_auth, try_refresh_spotify_token
from app.services import ReviewService
from app.extensions import db, limiter
from app.models import AlbumReview
from app.utils.viewer_util import optional_viewer_id
from app.schemas import ReviewFull, ReviewCreate, ReviewCreate, ReviewUpdate
from app.exceptions import ResourceNotFoundError, AuthenticationError, AuthorizationError

reviews_bp = Blueprint('reviews', __name__, url_prefix='/api/reviews')

@reviews_bp.route('', methods=['POST'])
@require_auth
@limiter.limit("5 per minute")
@try_refresh_spotify_token
def create_review(current_user):
    """
    Cria uma nova review completa.
    """
    payload_validado = ReviewCreate.model_validate(request.json)

    result_orm = ReviewService.create_review(current_user, payload_validado.model_dump())

    return success_response(
        data=ReviewFull.model_validate(result_orm).model_dump(mode='json'),
        message="Review salva com sucesso!",
        status_code=201
    )

@reviews_bp.route('/<uuid:review_id>', methods=['GET'])
def get_review_details(review_id):
    """
    Busca review pelo UUID.
    """
    current_user_id = optional_viewer_id()

    review = db.session.get(AlbumReview, review_id)
    if not review:
        raise ResourceNotFoundError("Review")
    
    # Se for privada e quem tá pedindo não for o dono, bloqueia!
    if review.is_private and str(review.user_id) != str(current_user_id):
        # Token enviado e recusado: 401, para o front encerrar a sessão vencida
        if not current_user_id and request.headers.get('Authorization'):
            raise AuthenticationError("Token inválido ou expirado.")
        raise AuthorizationError("Esta review é privada.")
    
    return success_response(data=ReviewFull.model_validate(review).model_dump(mode='json'))

@reviews_bp.route('/<uuid:review_id>', methods=['PUT'])
@require_auth
def update_review(current_user, review_id):
    """
    Atualiza uma review existente (texto, privacidade, notas ou data).
    """
    payload_validado = ReviewUpdate.model_validate(request.json or {})

    #  Passa os dados para o Service. 
    # só manda pro Service as chaves que o usuário REALMENTE enviou no JSON.
    updated_review = ReviewService.update_review(
        user=current_user,
        review_id=review_id,
        payload=payload_validado.model_dump(exclude_unset=True)
    )

    # Retorna a review atualizada, formatando a saída com o ReviewFull
    return success_response(
        data=ReviewFull.model_validate(updated_review).model_dump(mode='json'),
        message="Review atualizada com sucesso!"
    )

@reviews_bp.route('/<uuid:review_id>', methods=['DELETE'])
@require_auth
def delete_review(current_user, review_id):
    """
    Apaga uma review do usuário.
    """
    # Chama o service para deletar e recalcular as streaks
    ReviewService.delete_review(current_user, review_id)
    
    return success_response(
        message="Review deletada com sucesso."
    )