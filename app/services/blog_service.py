from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import String, and_, cast, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload
from app.extensions import db
from app.models import AlbumReview, BlogPost, BlogPostMention
from app.exceptions import ResourceNotFoundError, AuthorizationError
from app.schemas import PostCreate, PostUpdate, BlogPostDetail, PaginatedBlogPostResponse, BlogPostList
from app.services.interaction_service import InteractionService
from app.utils import generate_unique_slug, sanitize_post_html, sync_post_mentions

# Rotas fixas que impediriam de abrir um post com o mesmo slug:
# my-posts (na API e no front) e /blog/write (editor do front)
RESERVED_SLUGS = ('my-posts', 'write')

SLUG_ATTEMPTS = 3

class BlogService:
    @staticmethod
    def _get_post_and_verify_author(post_id, user_id):
        """Busca o post pela sintaxe nova e garante que o usuário é o dono."""
        post = db.session.get(BlogPost, post_id)
        
        if not post:
            raise ResourceNotFoundError("Post") 

        if str(post.user_id) != str(user_id):
            raise AuthorizationError("Você não tem permissão para realizar esta ação.")
            
        return post

    @staticmethod
    def create_post(user, data: PostCreate) -> BlogPostDetail:
        """
        Cria um novo post. 
        As menções polimórficas devem vir no array 'mentions'.
        """
        base_slug_text = data.slug if data.slug else data.title
        content = sanitize_post_html(data.content)

        for attempt in range(SLUG_ATTEMPTS + 1):
            slug = generate_unique_slug(base_slug_text, BlogPost, db.session, reserved=RESERVED_SLUGS)
            if attempt == SLUG_ATTEMPTS:
                slug = f"{slug}-{uuid4().hex[:8]}"

            post = BlogPost(
                user_id=user.id,
                title=data.title,
                slug=slug,
                summary=data.summary,
                content=content,
                cover_image_url=data.cover_image_url,
                status='DRAFT'
            )
            try:
                with db.session.begin_nested():
                    db.session.add(post)
                break
            except IntegrityError:
                # Outra requisição gravou o mesmo slug depois da consulta
                if attempt == SLUG_ATTEMPTS:
                    raise

        if data.mentions:
            sync_post_mentions(post.id, data.mentions, db.session, BlogPostMention)

        db.session.commit()
        return BlogPostDetail.model_validate(post)

    @staticmethod
    def update_post(post_id, user_id, data: PostUpdate) -> BlogPostDetail:
        """Atualiza o post e sincroniza as menções."""
        post = BlogService._get_post_and_verify_author(post_id, user_id)

        update_data = data.model_dump(exclude_unset=True)

        if 'title' in update_data: post.title = update_data['title']
        if 'summary' in update_data: post.summary = update_data['summary']
        if 'content' in update_data: post.content = sanitize_post_html(update_data['content'])
        if 'cover_image_url' in update_data: post.cover_image_url = update_data['cover_image_url']

        if 'status' in update_data:
            if update_data['status'] == 'PUBLISHED' and post.status != 'PUBLISHED':
                post.published_at = datetime.now(timezone.utc)
            post.status = update_data['status']

        if data.mentions is not None:
            sync_post_mentions(post.id, data.mentions, db.session, BlogPostMention)

        db.session.commit()
        return BlogPostDetail.model_validate(post)

    @staticmethod
    def get_post_by_slug(slug, viewer_id=None) -> BlogPostDetail:
        """Busca para leitura. Post não publicado só existe para o próprio autor."""
        post = BlogPost.query.filter_by(slug=slug).first()

        if not post or (post.status != 'PUBLISHED' and str(post.user_id) != str(viewer_id)):
            raise ResourceNotFoundError("Post")

        return BlogPostDetail.model_validate(post)

    @staticmethod
    def get_user_post(user, post_id) -> BlogPostDetail:
        """Post do próprio usuário pelo id, em qualquer status."""
        post = BlogPost.query.filter_by(id=post_id, user_id=user.id).first()
        if not post:
            raise ResourceNotFoundError("Post")

        return BlogPostDetail.model_validate(post)

    @staticmethod
    def _published_posts():
        """Publicados, do mais recente ao mais antigo. O id desempata: sem ele, a paginação repete ou pula post."""
        return BlogPost.query.filter_by(status='PUBLISHED')\
            .order_by(BlogPost.published_at.desc().nulls_last(), BlogPost.id)

    @staticmethod
    def _mentions_any(album_id=None, track_id=None, artist_ids=()):
        """
        Condição: o post menciona o álbum, a faixa ou um dos artistas. Mencionar uma faixa ou uma
        review pública do álbum também é mencionar o álbum.
        """
        mention = BlogPostMention
        targets = [and_(mention.target_type == 'ARTIST', mention.target_id.in_(artist_ids))]
        if track_id:
            targets.append(and_(mention.target_type == 'TRACK', mention.target_id == track_id))
        if album_id:
            public_reviews = db.session.query(cast(AlbumReview.id, String)).filter(
                AlbumReview.spotify_album_id == album_id, AlbumReview.is_private == False
            )
            targets += [
                and_(mention.target_type == 'ALBUM', mention.target_id == album_id),
                and_(mention.target_type == 'TRACK', mention.spotify_album_id == album_id),
                and_(mention.target_type == 'REVIEW', mention.target_id.in_(public_reviews)),
            ]
        return BlogPost.mentions.any(or_(*targets))

    @staticmethod
    def list_posts(page=1, per_page=10, mentioning: dict = None) -> PaginatedBlogPostResponse:
        """
        Posts publicados de todos. Rascunho fica de fora até para o dono.
        Com `mentioning` (argumentos de _mentions_any), só os que mencionam um dos alvos.
        """
        query = BlogService._published_posts()
        if mentioning is not None:
            query = query.filter(BlogService._mentions_any(**mentioning))

        paginacao = query\
            .options(joinedload(BlogPost.author))\
            .paginate(page=page, per_page=per_page, error_out=False)

        return PaginatedBlogPostResponse(
            items=[BlogPostList.model_validate(p) for p in paginacao.items],
            total=paginacao.total,
            page=paginacao.page,
            pages=paginacao.pages
        )

    @staticmethod
    def list_user_posts(user, page=1, per_page=10, status=None) -> PaginatedBlogPostResponse:
        """Lista posts do usuário logado, opcionalmente filtrado por status."""
        query = BlogPost.query.filter_by(user_id=user.id).order_by(BlogPost.created_at.desc(), BlogPost.id)
        
        if status:
            query = query.filter_by(status=status)
            
        paginacao = query.paginate(page=page, per_page=per_page, error_out=False)

        return PaginatedBlogPostResponse(
            items=[BlogPostList.model_validate(p) for p in paginacao.items],
            total=paginacao.total,
            page=paginacao.page,
            pages=paginacao.pages
        )

    @staticmethod
    def list_published_by_user(user_id, page=1, per_page=10) -> PaginatedBlogPostResponse:
        """Posts publicados de um usuário, para o perfil. Rascunho fica de fora até para o dono."""
        paginacao = BlogService._published_posts().filter_by(user_id=user_id)\
            .paginate(page=page, per_page=per_page, error_out=False)

        return PaginatedBlogPostResponse(
            items=[BlogPostList.model_validate(p) for p in paginacao.items],
            total=paginacao.total,
            page=paginacao.page,
            pages=paginacao.pages
        )

    @staticmethod
    def delete_post(post_id, user_id):
        """Deleta um post, com os comentários e votos (CASCADE deleta as menções junto!)"""
        post = BlogService._get_post_and_verify_author(post_id, user_id)

        InteractionService.delete_for_target('POST', post.id)
        db.session.delete(post)
        db.session.commit()
        return True
