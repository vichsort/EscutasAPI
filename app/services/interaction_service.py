import uuid
from datetime import datetime, timezone
from sqlalchemy import func, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import joinedload
from app.extensions import db
from app.schemas import PaginatedCommentResponse
from app.models import Comment, Vote, AlbumReview, BlogPost
from app.models.interaction import vote_counts
from app.serialization import iso_utc
from app.exceptions import BusinessRuleError, ResourceNotFoundError

# Nome do alvo na mensagem de erro, que o front mostra ao usuário
TARGET_NAMES = {'REVIEW': 'Review', 'POST': 'Post', 'COMMENT': 'Comentário'}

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
            raise ResourceNotFoundError(TARGET_NAMES[target_type])

        InteractionService._assert_visible(target, target_type, viewer_id)
        return target_type

    @staticmethod
    def _assert_visible(target, target_type: str, viewer_id=None):
        if target_type == 'COMMENT':
            # A visibilidade do comentário é a do conteúdo onde ele foi feito.
            parent = InteractionService._get_target(target.target_id, target.target_type)
            if not parent:
                raise ResourceNotFoundError(TARGET_NAMES['COMMENT'])
            InteractionService._assert_visible(parent, target.target_type, viewer_id)
            return

        is_owner = viewer_id is not None and str(target.user_id) == str(viewer_id)
        if is_owner:
            return
        if target_type == 'REVIEW' and target.is_private:
            raise ResourceNotFoundError(TARGET_NAMES['REVIEW'])
        if target_type == 'POST' and target.status != 'PUBLISHED':
            raise ResourceNotFoundError(TARGET_NAMES['POST'])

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
    def _parse_cursor(cursor: str):
        """Data (em UTC, sem fuso, como no banco) e id do último comentário já entregue."""
        try:
            created_at, comment_id = cursor.split('|')
            created_at = datetime.fromisoformat(created_at).astimezone(timezone.utc).replace(tzinfo=None)
            return created_at, uuid.UUID(comment_id)
        except (ValueError, OverflowError):
            raise BusinessRuleError("Cursor de comentários inválido.")

    @staticmethod
    def get_comments(target_id: str, target_type: str, page: int = 1, per_page: int = 10, viewer_id=None, cursor=None):
        """
        Comentários do mais recente ao mais antigo.

        O número da página desloca quando alguém comenta ou apaga entre uma busca e outra.
        Para continuar a lista sem repetir nem pular, passe em `cursor` o next_cursor da
        resposta anterior: `page` é ignorado, e `pages` conta só o que falta.
        """
        valid_type = InteractionService._validate_target(target_id, target_type, viewer_id)
        comments = Comment.query.filter_by(target_id=target_id, target_type=valid_type)

        rest = comments
        if cursor:
            page = 1
            rest = comments.filter(tuple_(Comment.created_at, Comment.id) < InteractionService._parse_cursor(cursor))

        paginacao = rest.options(joinedload(Comment.author))\
            .order_by(Comment.created_at.desc(), Comment.id.desc())\
            .paginate(page=page, per_page=per_page, error_out=False)

        next_cursor = None
        if paginacao.has_next and paginacao.items:
            last = paginacao.items[-1]
            next_cursor = f"{iso_utc(last.created_at)}|{last.id}"

        votes = InteractionService._count_votes('COMMENT', [c.id for c in paginacao.items], viewer_id)

        return PaginatedCommentResponse(
            items=[c.to_dict(votes.get(c.id)) for c in paginacao.items],
            total=comments.count() if cursor else paginacao.total,
            page=paginacao.page,
            pages=paginacao.pages,
            per_page=paginacao.per_page,
            has_next=paginacao.has_next,
            has_prev=paginacao.has_prev,
            next_cursor=next_cursor
        )

    @staticmethod
    def delete_comment(user_id: str, comment_id: str):
        """Deleta um comentário (Apenas o autor pode deletar)."""
        comment = Comment.query.filter_by(id=comment_id, user_id=user_id).first()
        if not comment:
            raise ResourceNotFoundError("Comentário")

        InteractionService.delete_for_target('COMMENT', comment.id)
        db.session.delete(comment)
        db.session.commit()
        return True

    @staticmethod
    def delete_for_target(target_type: str, target_id):
        """
        Apaga os comentários e votos de um alvo que vai ser excluído, e os votos desses
        comentários: target_id não tem chave estrangeira, então o banco não faz isso.
        Não faz commit: entra na mesma transação da exclusão do alvo.
        """
        InteractionService.delete_for_targets(target_type, [target_id])

    @staticmethod
    def delete_for_targets(target_type: str, target_ids):
        """O mesmo que delete_for_target para vários alvos: uma lista de ids ou um select deles."""
        comments = Comment.query.filter(Comment.target_type == target_type, Comment.target_id.in_(target_ids))
        Vote.query.filter(
            Vote.target_type == 'COMMENT',
            Vote.target_id.in_(comments.with_entities(Comment.id))
        ).delete(synchronize_session=False)
        comments.delete(synchronize_session=False)
        Vote.query.filter(Vote.target_type == target_type, Vote.target_id.in_(target_ids))\
            .delete(synchronize_session=False)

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
        ).with_for_update().first()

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
            # Não existia voto, cria um novo. Num clique duplo, a outra requisição pode ter
            # gravado o dela depois da leitura acima: fica um voto só, com o valor desta.
            db.session.execute(
                insert(Vote)
                .values(user_id=user_id, target_id=target_id, target_type=valid_type, value=value)
                .on_conflict_do_update(constraint='uix_user_interaction_vote', set_={'value': value})
            )

        db.session.commit()
        return action_result

    @staticmethod
    def get_vote_counts(target_id: str, target_type: str, viewer_id=None):
        """
        Totais de votos, saldo (score) e o voto de quem pede: 1, -1 ou None (sem voto ou sem login).
        """
        valid_type = InteractionService._validate_target(target_id, target_type, viewer_id)

        target_id = uuid.UUID(str(target_id))
        return InteractionService._count_votes(valid_type, [target_id], viewer_id).get(target_id) or vote_counts()

    @staticmethod
    def _count_votes(target_type: str, target_ids: list, viewer_id=None) -> dict:
        """
        {id: votos} de vários alvos do mesmo tipo, em uma consulta só. Quem não tem voto fica de fora.
        Não confere a visibilidade: quem chama já validou os alvos.
        """
        if not target_ids:
            return {}

        rows = db.session.query(
            Vote.target_id,
            func.count().filter(Vote.value == 1),
            func.count().filter(Vote.value == -1),
            func.max(Vote.value).filter(Vote.user_id == viewer_id)
        ).filter(Vote.target_type == target_type, Vote.target_id.in_(target_ids)).group_by(Vote.target_id)

        return {target_id: vote_counts(*counts) for target_id, *counts in rows}
