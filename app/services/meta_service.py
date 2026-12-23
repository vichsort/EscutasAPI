from app.extensions import db
from app.models import MonthlyMeta, AlbumReview
from app.exceptions import BusinessRuleError
from app.utils import generate_monthly_title
from app.utils.date_util import in_brasilia_month
from app.constants import MONTH_TITLE_DEFAULTS, MONTH_TITLE_MAX_LENGTH

class MetaService:
    @staticmethod
    def set_monthly_title(user_id: str, month: int, year: int, title: str):
        """
        Define ou atualiza o título temático de um mês para o usuário (Upsert).
        """
        # Validações de segurança e regra de negócio
        if not title or len(title) > MONTH_TITLE_MAX_LENGTH:
            raise BusinessRuleError(f"O título deve ter entre 1 e {MONTH_TITLE_MAX_LENGTH} caracteres.")
        if not (1 <= month <= 12):
            raise BusinessRuleError("Mês inválido.")

        # Busca pra ver se o cara já tem um título nesse mês
        meta = MonthlyMeta.query.filter_by(user_id=user_id, month=month, year=year).first()
        
        if meta:
            # Upsert: Já existe? Só atualiza o texto!
            meta.title = title
        else:
            # Não existe? Cria um novo do zero.
            meta = MonthlyMeta(user_id=user_id, month=month, year=year, title=title)
            db.session.add(meta)
        
        db.session.commit()
        return meta

    @staticmethod
    def get_monthly_title(user_id: str, month: int, year: int) -> str:
        """
        Busca o título de um mês. Retorna None se não existir.
        """
        meta = MonthlyMeta.query.filter_by(user_id=user_id, month=month, year=year).first()
        return meta.title if meta else None

    @staticmethod
    def suggest_monthly_title(user_id, month, year, previous=None) -> str:
        """
        Sorteia um título a partir das reviews do mês, inclusive as privadas. Não grava nada:
        quem grava é o set_monthly_title. `previous` é o título na tela, para não repetir.
        """
        reviews = AlbumReview.query.filter(
            AlbumReview.user_id == user_id,
            in_brasilia_month(AlbumReview.created_at, month, year)
        ).all()

        if not reviews:
            raise BusinessRuleError("Você ainda não tem reviews neste mês para gerar um título.")

        return generate_monthly_title(
            [genre for review in reviews for genre in review.artist_genres or []],
            artists=[review.artist_name for review in reviews],
            previous=previous,
            defaults=MONTH_TITLE_DEFAULTS
        )
