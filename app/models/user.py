from app.extensions import db
from datetime import datetime, timedelta, timezone
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.hybrid import hybrid_property
import uuid
from app.constants import DISPLAY_NAME_MAX_LENGTH

class User(db.Model):
    __tablename__ = 'users'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    spotify_id = db.Column(db.String(100), unique=True, nullable=False, index=True)
    # 'account_id' do GET /me (mai/2026): identificador imutável da conta, recomendado
    # pelo Spotify para vincular usuários. Nullable porque usuários antigos só ganham no próximo login.
    spotify_account_id = db.Column(db.String(100), unique=True, nullable=True, index=True)
    # Nome vindo do Spotify, regravado a cada login. Para exibir, use display_name
    spotify_display_name = db.Column('display_name', db.String(150))
    # Nome escolhido nas configurações; nulo usa o do Spotify
    custom_display_name = db.Column(db.String(DISPLAY_NAME_MAX_LENGTH), nullable=True)
    avatar_url = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    access_token = db.Column(db.Text, nullable=True)
    refresh_token = db.Column(db.Text, nullable=True)
    # Valor da última review criada ou apagada; para exibir, use live_streak
    current_streak = db.Column(db.Integer, default=0)
    longest_streak = db.Column(db.Integer, default=0)

    # Timestamp unix; BigInteger porque Integer (32 bits) estoura em 2038
    token_expires_at = db.Column(db.BigInteger, nullable=True)

    # Preferências: como uma review nova começa no front
    default_rating_mode = db.Column(db.String(10), nullable=False, default='numeric', server_default='numeric')
    default_review_private = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    canonical_tracks_mode = db.Column(db.String(10), nullable=False, default='smart', server_default='smart')  # CanonicalTracksMode
    default_numeric_score = db.Column(db.Float, nullable=False, default=5.0, server_default='5')
    default_legacy_score = db.Column(db.Float, nullable=False, default=6.5, server_default='6.5')  # 'good'

    # Relacionamento: Um usuário tem muitas avaliações de álbuns
    reviews = db.relationship('AlbumReview', backref='user', lazy=True)

    @hybrid_property
    def display_name(self):
        """Nome a exibir, na instância e nas consultas (User.display_name): o escolhido ou o do Spotify."""
        return self.custom_display_name or self.spotify_display_name

    @display_name.inplace.setter
    def _display_name_setter(self, value):
        self.spotify_display_name = value

    @display_name.inplace.expression
    @classmethod
    def _display_name_expression(cls):
        return db.func.coalesce(cls.custom_display_name, cls.spotify_display_name)

    @property
    def delete_confirmation(self):
        """O que a pessoa digita para excluir a conta. Espaços seguidos viram um, como a tela mostra."""
        return ' '.join((self.display_name or '').split()) or self.spotify_id

    @property
    def live_streak(self):
        """Streak para exibição: 0 quando a última review é de antes de ontem. Não grava nada."""
        if not self.current_streak:
            return 0
        from app.models.review import AlbumReview
        from app.utils.date_util import brasilia_date, now_brasilia
        last_review = db.session.query(db.func.max(brasilia_date(AlbumReview.created_at)))\
            .filter(AlbumReview.user_id == self.id).scalar()
        # Mesmo "hoje" de StatsService.calculate_and_update_streak
        if not last_review or last_review < now_brasilia().date() - timedelta(days=1):
            return 0
        return self.current_streak

    @property
    def review_count(self):
        """Todas as reviews, inclusive as privadas: só para o próprio dono"""
        from app.models.review import AlbumReview
        return db.session.query(AlbumReview).filter_by(user_id=self.id).count()

    @property
    def public_review_count(self):
        from app.models.review import AlbumReview
        return db.session.query(AlbumReview).filter_by(user_id=self.id, is_private=False).count()

    @property
    def platinum_count(self):
        """Conta o total de platinas do usuário dinamicamente"""
        from app.models.platinum import UserPlatinum
        return db.session.query(UserPlatinum).filter_by(user_id=self.id).count()

    @property
    def blog_post_count(self):
        """Todos os posts, inclusive os rascunhos: só para o próprio dono"""
        from app.models.post import BlogPost
        return db.session.query(BlogPost).filter_by(user_id=self.id).count()

    @property
    def public_blog_post_count(self):
        from app.models.post import BlogPost
        return db.session.query(BlogPost).filter_by(user_id=self.id, status='PUBLISHED').count()

    @property
    def comment_count(self):
        """Todos os comentários, inclusive em conteúdo privado: só para o próprio dono"""
        from app.models.interaction import Comment
        return db.session.query(Comment).filter_by(user_id=self.id).count()

    @property
    def public_comment_count(self):
        from app.models.interaction import Comment, on_public_content
        return db.session.query(Comment).filter(Comment.user_id == self.id, on_public_content(Comment)).count()

    @property
    def vote_count(self):
        """Todos os votos, inclusive em conteúdo privado: só para o próprio dono"""
        from app.models.interaction import Vote
        return db.session.query(Vote).filter_by(user_id=self.id).count()

    @property
    def public_vote_count(self):
        from app.models.interaction import Vote, on_public_content
        return db.session.query(Vote).filter(Vote.user_id == self.id, on_public_content(Vote)).count()

    @property
    def ranks(self):
        """Ranks/badges com tudo que o usuário fez, inclusive o privado: só para o próprio dono"""
        return self.ranks_for(self.review_count, self.blog_post_count, self.comment_count, self.vote_count)

    def ranks_for(self, review_count, post_count, comment_count, vote_count):
        """
        Calcula e retorna os ranks/badges do usuário dinamicamente
        com base nas constantes e estatísticas atuais.
        """
        from app.constants import USER_RANKS
        
        user_ranks = {}
        
        def get_rank_title(category, count):
            """Função auxiliar para varrer os levels e achar o título correto."""
            levels = USER_RANKS.get(category, {})
            # Começa verificando do maior pro menor
            if count >= levels.get('LEVEL_3', {}).get('min', float('inf')): 
                return levels['LEVEL_3']['title']
            if count >= levels.get('LEVEL_2', {}).get('min', float('inf')): 
                return levels['LEVEL_2']['title']
            if count >= levels.get('LEVEL_1', {}).get('min', float('inf')): 
                return levels['LEVEL_1']['title']
            
            # Se não atingiu nem o Level 1, retorna o DEFAULT (se existir) ou None
            return levels.get('DEFAULT')

        user_ranks['review'] = get_rank_title('REVIEW', review_count)
        user_ranks['platinum'] = get_rank_title('PLATINUM', self.platinum_count)
        user_ranks['streak'] = get_rank_title('STREAK', self.live_streak)

        user_ranks['post'] = get_rank_title('POST', post_count)
        
        user_ranks['comment'] = get_rank_title('COMMENT', comment_count)
        
        user_ranks['vote'] = get_rank_title('VOTE', vote_count)

        # Retorna apenas os ranks que o usuário efetivamente conquistou (remove os Nones)
        return {k: v for k, v in user_ranks.items() if v is not None}

    def update_tokens(self, token_info):
        """
        Atualiza os tokens e o tempo de expiração de forma centralizada.
        """
        self.access_token = token_info['access_token']
        # O refresh token nem sempre vem na renovação, então só atualizamos se vier
        if token_info.get('refresh_token'):
            self.refresh_token = token_info['refresh_token']
        self.token_expires_at = token_info['expires_at']

    def __repr__(self):
        return f'<User {self.id}>'