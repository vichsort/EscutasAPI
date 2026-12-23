import uuid
from datetime import datetime, timezone
from sqlalchemy import and_, or_
from sqlalchemy.dialects.postgresql import UUID
from app.extensions import db
from app.serialization import iso_utc

def on_public_content(model):
    """
    Filtro para Comment ou Vote: só o que foi feito em review pública ou post publicado.
    O voto em comentário segue a visibilidade do conteúdo onde o comentário está.
    """
    from app.models.post import BlogPost
    from app.models.review import AlbumReview

    def on(target_type, target_ids):
        return and_(model.target_type == target_type, model.target_id.in_(target_ids))

    filters = [
        on('REVIEW', db.select(AlbumReview.id).where(AlbumReview.is_private == False)),
        on('POST', db.select(BlogPost.id).where(BlogPost.status == 'PUBLISHED')),
    ]
    if model is Vote:
        filters.append(on('COMMENT', db.select(Comment.id).where(on_public_content(Comment))))
    return or_(*filters)

def vote_counts(upvotes=0, downvotes=0, user_vote=None):
    """Votos de um alvo como a API responde. user_vote é o de quem pede: 1, -1 ou None."""
    return {
        "upvotes": upvotes,
        "downvotes": downvotes,
        "score": upvotes - downvotes,
        "user_vote": user_vote
    }

class Comment(db.Model):
    """
    Tabela polimórfica de comentários. 
    Pode ser usada para comentar em Reviews ou Blog Posts.
    """
    __tablename__ = 'comments'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = db.Column(UUID(as_uuid=True), db.ForeignKey('users.id', ondelete="CASCADE"), nullable=False)
    
    # Alvo do comentário
    target_id = db.Column(UUID(as_uuid=True), nullable=False, index=True)
    target_type = db.Column(db.String(20), nullable=False, index=True) # 'REVIEW' ou 'POST'
    
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    # Relacionamento para acessar os dados do autor facilmente
    author = db.relationship('User', backref=db.backref('comments', lazy=True))

    def to_dict(self, votes=None):
        """votes: contagem no formato de vote_counts(); sem ela, o comentário sai sem votos."""
        return {
            "id": str(self.id),
            "user_id": str(self.user_id),
            "author_name": self.author.display_name if self.author else "Usuário Removido",
            "author": {
                "id": str(self.user_id),
                "display_name": self.author.display_name if self.author else None,
                "avatar_url": self.author.avatar_url if self.author else None
            },
            "content": self.content,
            "created_at": iso_utc(self.created_at),
            "votes": votes or vote_counts()
        }

class Vote(db.Model):
    """
    Tabela polimórfica de votos (Upvote/Downvote).
    Pode ser usada para Reviews, Blog Posts e até nos próprios Comentários!
    """
    __tablename__ = 'votes'

    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = db.Column(UUID(as_uuid=True), db.ForeignKey('users.id', ondelete="CASCADE"), nullable=False)
    
    # Alvo do voto
    target_id = db.Column(UUID(as_uuid=True), nullable=False, index=True)
    target_type = db.Column(db.String(20), nullable=False, index=True) # 'REVIEW', 'POST', 'COMMENT'
    
    # Valor: +1 para Upvote, -1 para Downvote
    value = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        # Regra de Ouro: Um usuário só pode votar uma vez em cada alvo.
        db.UniqueConstraint('user_id', 'target_id', 'target_type', name='uix_user_interaction_vote'),
    )