from flask import Blueprint, request
from app.extensions import limiter
from app.utils import success_response, paginated_response, require_auth, ensure_spotify_token
from app.utils.viewer_util import optional_viewer_id
from app.services import AlbumService, CustomAlbumService, ReviewService
from app.exceptions import BusinessRuleError, ResourceNotFoundError
from app.schemas import AlbumReviewsQuery, CurationVoteInput, CustomAlbumCreate

albums_bp = Blueprint('albums', __name__, url_prefix='/api/albums')

@albums_bp.route('/search', methods=['GET'])
@require_auth
@limiter.limit("60 per minute")
@ensure_spotify_token
def search_albums(current_user):
    """
    Busca álbuns no Spotify.
    """
    query = request.args.get('q')
    
    if not query:
        raise BusinessRuleError("O termo de busca 'q' é obrigatório.")

    results = AlbumService.search_albums(current_user, query)

    data = [album.model_dump(mode='json') for album in results]
    
    return success_response(
        data=data, 
        message=f"Encontrados {len(results)} álbuns."
    )

@albums_bp.route('/<spotify_id>', methods=['GET'])
@require_auth
@ensure_spotify_token
def get_album_details(current_user, spotify_id):
    """
    Retorna os detalhes completos de um álbum.
    """
    album = AlbumService.get_album_details(current_user, spotify_id)

    if not album:
        raise ResourceNotFoundError("Álbum")

    return success_response(
        data=album.model_dump(mode='json'),
        message="Detalhes do álbum recuperados."
    )

@albums_bp.route('/<spotify_id>/reviews', methods=['GET'])
def get_album_reviews(spotify_id):
    """
    Reviews públicas do álbum e as do próprio usuário. O meta leva o resumo do álbum e a
    média da comunidade. Não exige login nem fala com o Spotify.
    """
    query_data = AlbumReviewsQuery.model_validate(request.args.to_dict())

    pagination, extra_meta = ReviewService.get_album_reviews(
        album_id=spotify_id,
        page=query_data.page,
        per_page=query_data.per_page,
        viewer_id=optional_viewer_id()
    )

    return paginated_response(pagination, message="Reviews do álbum recuperadas.", extra_meta=extra_meta)

@albums_bp.route('/<spotify_id>/curate', methods=['POST'])
@require_auth
@limiter.limit("30 per minute")
def curate_album(current_user, spotify_id):
    """
    Registra ou troca o voto do usuário sobre o status de Platina do álbum.
    Body: {"is_canonical": true/false}
    """
    payload = CurationVoteInput.model_validate(request.json or {})
    
    curation = AlbumService.curate(current_user, spotify_id, payload.is_canonical)

    return success_response(
        message="Voto de curadoria registrado. A comunidade agradece!",
        data=curation.model_dump(mode='json')
    )

@albums_bp.route('/<spotify_id>/curate', methods=['DELETE'])
@require_auth
@limiter.limit("30 per minute")
def remove_curation_vote(current_user, spotify_id):
    """Retira o voto do usuário."""
    curation = AlbumService.curate(current_user, spotify_id, None)

    return success_response(message="Voto retirado.", data=curation.model_dump(mode='json'))

@albums_bp.route('/custom', methods=['POST'])
@require_auth
@limiter.limit("30 per minute")
def create_custom_album(current_user):
    """
    Cria um álbum customizado com base nos dados fornecidos pelo usuário.
    O payload deve conter nome, artista e pelo menos uma faixa; a cover_url é opcional.
    """
    payload = CustomAlbumCreate.model_validate(request.json)
    album = CustomAlbumService.create_custom_album(current_user, payload)

    return success_response(
        data=album.model_dump(mode='json'),
        message="Álbum customizado criado com sucesso!",
        status_code=201
    )