from app.extensions import db
from app.models import User
from app.utils import get_monthly_summary, generate_monthly_post_content
from app.services.spotify_service import SpotifyService
from app.services.blog_service import BlogService
from app.schemas.blog import PostCreate
from app.exceptions import BusinessRuleError
from app.constants import MESES

class WrappedService:
    """
    O Maestro. 
    Coordena a extração de dados, a API do Spotify e a criação do rascunho no Blog.
    """

    @staticmethod
    def generate_wrapped(user_id: str, month: int, year: int):
        user = db.session.get(User, user_id)
        if not user:
            raise BusinessRuleError("Usuário não encontrado.")

        stats = get_monthly_summary(user_id, month, year, db.session)
        
        if not stats or stats['total_reviews'] == 0:
            raise BusinessRuleError(f"Você não possui avaliações suficientes em {month}/{year} para gerar um Wrapped.")

        best_review = stats['best_review']
        best_album_id = best_review.spotify_album_id

        if best_album_id.startswith('custom:'):
            # Não existe no Spotify: vale o que foi gravado na review
            best_album_name = best_review.album_name
            best_album_artist = best_review.artist_name
            best_album_cover = best_review.cover_url
        else:
            best_album_data = SpotifyService.get_client().album(best_album_id)
            best_album_name = best_album_data['name']
            best_album_artist = best_album_data['artists'][0]['name']
            best_album_cover = best_album_data['images'][0]['url'] if best_album_data['images'] else None

        track_uris = [f"spotify:track:{track_id}" for track_id in stats['playlist_track_ids']]

        # 4. Criar a Playlist no Spotify (sem faixas, não há playlist nem link)
        nome_mes = MESES.get(month, "Mês")
        playlist_url = None

        if track_uris:
            playlist_name = f"Meus Favoritos: {nome_mes} / {year} - Escutas"
            playlist_desc = f"A nata do que eu ouvi em {nome_mes} de {year}. Curadoria gerada automaticamente."

            playlist_id = SpotifyService.create_user_playlist(user, playlist_name, playlist_desc)
            # Playlist vazia ou pela metade não é linkada no post (o erro já foi para o log)
            if playlist_id and SpotifyService.add_tracks_to_playlist(user, playlist_id, track_uris):
                playlist_url = f"https://open.spotify.com/playlist/{playlist_id}"

        # 5. Chama o Ghost Writer para gerar o Texto em HTML
        title, summary, content = generate_monthly_post_content(
            month=month,
            year=year,
            stats=stats,
            best_album_name=best_album_name,
            best_album_artist=best_album_artist,
            playlist_url=playlist_url
        )

        # 6. Salva no Blog como Rascunho (DRAFT)
        # O pulo do gato: já enviamos a capa do álbum de ouro e a menção polimórfica!
        post_data = PostCreate(
            title=title,
            summary=summary,
            content=content,
            cover_image_url=best_album_cover,
            slug=None, # O gerador inteligente de slug fará o trabalho
            mentions=[
                {"target_type": "ALBUM", "target_id": best_album_id, "target_name": best_album_name}
            ]
        )

        draft_post = BlogService.create_post(user, post_data)

        # Retornamos o ID e o Slug do post recém-criado para o Front-end redirecionar o usuário
        return {
            "post_id": draft_post.id,
            "post_slug": draft_post.slug,
            "playlist_url": playlist_url
        }