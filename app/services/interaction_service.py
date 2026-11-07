from sqlalchemy import func
from app.extensions import db
from app.schemas import PaginatedCommentResponse
from app.models import Comment, Vote, AlbumReview,BlogPost
from app.exceptions import BusinessRuleError, ResourceNotFoundError

class InteractionService:

    @staticmethod
    def _validate_target(target_id: str, target_type: str, viewer_id=None):
        """
        Método interno guardião para garantir que o alvo do comentário/voto existe
        e é visível para quem pede (viewer_id). Review privada e post que não está
        PUBLISHED só são visíveis para o dono; para os demais devolve 404, igual a
        um alvo inexistente, para não revelar a existência.
        """
        target_type = target_type.upper()
        if target_type == 'REVIEW':
            target = db.session.get(AlbumReview, target_id)
        elif target_type == 'POST':
            target = db.session.get(BlogPost, target_id)
        elif target_type == 'COMMENT':
            target = db.session.get(Comment, target_id)
        else:
            raise BusinessRuleError("Tipo de alvo inválido. Use 'REVIEW', 'POST' ou 'COMMENT'.")

        if not target:
            raise ResourceNotFoundError(f"O alvo ({target_type})")

        InteractionService._assert_visible(target, target_type, viewer_id)
        return target_type

    @staticmethod
    def _assert_visible(target, target_type: str, viewer_id=None):
        if target_type == 'COMMENT':
            # A visibilidade do comentário é a do conteúdo onde ele foi feito.
            parent = InteractionService._get_target(target.target_id, target.target_type)
            if not parent:
                raise ResourceNotFoundError("O alvo (COMMENT)")
            InteractionService._assert_visible(parent, target.target_type, viewer_id)
            return

        is_owner = viewer_id is not None and str(target.user_id) == str(viewer_id)
        if is_owner:
            return
        if target_type == 'REVIEW' and target.is_private:
            raise ResourceNotFoundError("O alvo (REVIEW)")
        if target_type == 'POST' and target.status != 'PUBLISHED':
            raise ResourceNotFoundError("O alvo (POST)")

    @staticmethod
    def _get_target(target_id, target_type: str):
        model = {'REVIEW': AlbumReview, 'POST': BlogPost}.get(target_type)
        return db.session.get(model, target_id) if model else None

    @staticmethod
    def add_comment(user_id: str, target_id: str, target_type: str, content: str):
        """Cria um novo comentário."""
        if not content or not str(content).strip():
            raise BusinessRuleError("O comentário não pode estar vazio.")

        valid_type = InteractionService._validate_target(target_id, target_type, user_id)
        
        # Não permitimos comentários em comentários nesta versão para evitar complexidade extra.
        if valid_type == 'COMMENT':
            raise BusinessRuleError("Não é possível responder a um comentário diretamente nesta versão.")

        new_comment = Comment(
            user_id=user_id,
            target_id=target_id,
            target_type=valid_type,
            content=content.strip()
        )
        db.session.add(new_comment)
        db.session.commit()
        return new_comment

    @staticmethod
    def get_comments(target_id: str, target_type: str, page: int = 1, per_page: int = 10, viewer_id=None):
        """Busca os comentários de forma paginada."""
        valid_type = InteractionService._validate_target(target_id, target_type, viewer_id)
        
        paginacao = db.session.query(Comment).filter_by(
            target_id=target_id, 
            target_type=valid_type
        ).order_by(Comment.created_at.desc()).paginate(page=page, per_page=per_page)

        return PaginatedCommentResponse(
            items=[c.to_dict() for c in paginacao.items],
            total=paginacao.total,
            page=paginacao.page,
            pages=paginacao.pages,
            per_page=paginacao.per_page,
            has_next=paginacao.has_next,
            has_prev=paginacao.has_prev
        )

    @staticmethod
    def delete_comment(user_id: str, comment_id: str):
        """Deleta um comentário (Apenas o autor pode deletar)."""
        comment = Comment.query.filter_by(id=comment_id, user_id=user_id).first()
        if not comment:
            raise ResourceNotFoundError("Comentário não encontrado ou você não tem permissão para apagá-lo.")
        
        db.session.delete(comment)
        db.session.commit()
        return True

    @staticmethod
    def toggle_vote(user_id: str, target_id: str, target_type: str, value: int):
        """
        Lógica inteligente de Toggle:
        - Clicou Upvote e não tinha voto? Cria +1.
        - Clicou Upvote e já tinha Upvote? Remove o voto (fica 0).
        - Clicou Upvote e tinha Downvote? Atualiza para +1.
        """
        if value not in [1, -1]:
            raise BusinessRuleError("O voto deve ser 1 (Upvote) ou -1 (Downvote).")

        valid_type = InteractionService._validate_target(target_id, target_type, user_id)
        
        vote = Vote.query.filter_by(
            user_id=user_id, 
            target_id=target_id, 
            target_type=valid_type
        ).first()

        action_result = "added"

        if vote:
            if vote.value == value:
                # Clicou no mesmo botão que já estava ativo: Remove o voto
                db.session.delete(vote)
                action_result = "removed"
            else:
                # Trocou de ideia (ex: era Downvote, virou Upvote)
                vote.value = value
                action_result = "updated"
        else:
            # Não existia voto, cria um novo
            new_vote = Vote(
                user_id=user_id,
                target_id=target_id,
                target_type=valid_type,
                value=value
            )
            db.session.add(new_vote)

        db.session.commit()
        return action_result

    @staticmethod
    def get_vote_counts(target_id: str, target_type: str, viewer_id=None):
        """
        Calcula rapidamente o total de Upvotes, Downvotes e o Saldo (Score).
        """
        valid_type = InteractionService._validate_target(target_id, target_type, viewer_id)
        
        # Usamos o banco para somar tudo de uma vez
        votes = db.session.query(
            Vote.value, 
            func.count(Vote.id)
        ).filter_by(
            target_id=target_id, 
            target_type=valid_type
        ).group_by(Vote.value).all()

        upvotes = 0
        downvotes = 0

        for val, count in votes:
            if val == 1:
                upvotes = count
            elif val == -1:
                downvotes = count

        return {
            "upvotes": upvotes,
            "downvotes": downvotes,
            "score": upvotes - downvotes
        }