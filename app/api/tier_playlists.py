from flask import Blueprint, request
from app.extensions import limiter
from app.schemas import TierPlaylistInput, TierPlaylistQuery
from app.services import TierPlaylistService
from app.utils import success_response, require_auth, ensure_spotify_token

tier_playlists_bp = Blueprint('tier_playlists', __name__, url_prefix='/api/tier-playlists')

@tier_playlists_bp.route('', methods=['GET'])
@require_auth
def get_tier_playlist(current_user):
    """A playlist do tier no período (?tier=S&period=2026-12). Não consulta o Spotify."""
    query = TierPlaylistQuery.model_validate(request.args.to_dict())
    playlist = TierPlaylistService.get_playlist(current_user.id, query.tier, query.period)

    return success_response(data=playlist.model_dump(mode='json'), message="Playlist recuperada com sucesso.")

@tier_playlists_bp.route('', methods=['POST'])
@limiter.limit("5 per minute")
@require_auth
@ensure_spotify_token
def save_tier_playlist(current_user):
    """
    Cria ou atualiza, no Spotify do usuário logado, a playlist de um tier dele.
    Espera um JSON: {"tier": "S", "period": "2026-12", "name": "S de dezembro"}.
    """
    data = TierPlaylistInput.model_validate(request.get_json(force=True, silent=True))
    playlist = TierPlaylistService.save_playlist(current_user, data.tier, data.period, data.name)

    return success_response(data=playlist.model_dump(mode='json'), message="Playlist salva com sucesso.")
