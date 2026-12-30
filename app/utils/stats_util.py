from sqlalchemy import Numeric, cast, func, desc
from sqlalchemy.orm import selectinload
from app.models import AlbumReview, UserPlatinum
from app.extensions import db
from app.constants import TIER_THRESHOLDS
from app.utils.date_util import brasilia_date, in_brasilia_days, in_brasilia_month

#  - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -
#  - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -
# FUNÇÕES PARA O STATS SERVICE - - - - - - - - - - - - - - - - - - - - - - - - 
#  - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -
#  - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -
# obs. tudo aqui pra baixo em tese seria um repository, mas no momento só esse
# endpoiint de estatísticas é que precisa dessas queries mais complexas, então 
# deixei aqui por enquanto. Se a gente precisar dessas queries em outros lugares, 
# aí sim a gente refatora pra conter os tais repositories - gostaria de fazer
# agora já, mas vai aumentar a complexidade desnecessariamente.
#  - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -

# get_user_stats - - - - - - - - - - - - - - - - - - - - - - - - 
def count_user_reviews(user_id: str, is_public_view: bool, db_session) -> int:
    """Conta o total de reviews do usuário, respeitando a privacidade."""
    query = db_session.query(AlbumReview).filter(AlbumReview.user_id == user_id)
    if is_public_view:
        query = query.filter(AlbumReview.is_private == False)
    return query.count()

def count_user_platinums(user_id: str, db_session) -> int:
    """Conta o total de platinas de um usuário."""
    return db_session.query(UserPlatinum).filter(UserPlatinum.user_id == user_id).count()

def calculate_average_score(user_id: str, is_public_view: bool, db_session) -> float:
    """Calcula a média geral das notas do usuário."""
    query = db_session.query(func.avg(AlbumReview.average_score)).filter(AlbumReview.user_id == user_id)
    if is_public_view:
        query = query.filter(AlbumReview.is_private == False)
    
    result = query.scalar()
    return round(result, 2) if result else 0.0

def get_tier_distribution(user_id: str, is_public_view: bool, db_session) -> dict:
    """Calcula a distribuição de Tiers (S a E) para os gráficos."""
    query = db_session.query(
        AlbumReview.tier, 
        func.count(AlbumReview.id)
    ).filter(AlbumReview.user_id == user_id)
    
    if is_public_view:
        query = query.filter(AlbumReview.is_private == False)
        
    results = query.group_by(AlbumReview.tier).all()
    
    tier_dict = {threshold["tier"]: 0 for threshold in TIER_THRESHOLDS}
    for tier, count in results:
        if tier in tier_dict:
            tier_dict[tier] = count
    return tier_dict

def get_top_artists(user_id: str, is_public_view: bool, db_session, limit: int = 5) -> list:
    """Retorna os artistas mais avaliados pelo usuário."""
    query = db_session.query(
        AlbumReview.artist_name, 
        func.count(AlbumReview.id)
    ).filter(AlbumReview.user_id == user_id)
    
    if is_public_view:
        query = query.filter(AlbumReview.is_private == False)
        
    results = query.group_by(AlbumReview.artist_name)\
                    .order_by(desc(func.count(AlbumReview.id)))\
                    .limit(limit).all()
                    
    return [{"name": artist, "count": count} for artist, count in results]

# calculate_and_update_streak - - - - - - - - - - - - - - - -
def get_user_review_dates(user_id: str, db_session) -> list:
    """
    Busca todas as datas únicas (dias de Brasília) em que o usuário 
    fez reviews, ordenadas da mais recente para a mais antiga.
    """
    day = brasilia_date(AlbumReview.created_at)
    dates_query = db_session.query(day).filter(
        AlbumReview.user_id == user_id
    ).distinct().order_by(desc(day)).all()

    # Retorna uma lista limpa de objetos date do Python
    # Ex: [date(2023, 10, 20), date(2023, 10, 19)]
    return [d[0] for d in dates_query]

#  - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -
#  - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -
# FIM DAS FUNÇÕES PARA O STATS SERVICE - - - - - - - - - - - - - - - - - - - -
#  - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -
#  - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -

def get_monthly_summary(user_id, month: int, year: int, db_session) -> dict:
    """
    Varre o mês do usuário e devolve um dicionário com estatísticas brutas, ou None se não houver
    reviews. As privadas ficam de fora: o resumo vai para uma playlist pública.
    """
    in_month = (
        AlbumReview.user_id == user_id,
        AlbumReview.is_private == False,
        in_brasilia_month(AlbumReview.created_at, month, year)
    )
    base_query = db_session.query(AlbumReview).filter(*in_month)

    # Quantos álbuns ouviu?
    total_reviews = base_query.count()

    # Se o usuário não escreveu nenhuma review no mês, abortamos cedo!
    if total_reviews == 0:
        return None

    # Média Geral
    # O func.avg pede pro próprio PostgreSQL calcular a média, poupando a memória do servidor Python
    avg_rating_query = db_session.query(func.avg(AlbumReview.average_score)).filter(*in_month).scalar()
    
    avg_rating = round(avg_rating_query, 2) if avg_rating_query else 0.0

    # A maior nota do mês
    # Desempate: Se houver dois álbuns com nota 5, pega o mais recente
    # Sem média por último: no desc, o Postgres põe os nulos primeiro
    best_review = base_query.order_by(
        AlbumReview.average_score.desc().nulls_last(), 
        AlbumReview.created_at.desc()
    ).first()

    return {
        "month": month,
        "year": year,
        "total_reviews": total_reviews,
        "average_rating": avg_rating,
        "best_review": best_review,
        # O que vai tocar? A melhor faixa de cada álbum, na ordem das avaliações
        "playlist_track_ids": _best_track_ids(base_query.order_by(AlbumReview.created_at.asc()).all())
    }

def _best_track_ids(reviews: list) -> list:
    """
    A faixa de maior nota de cada review, sem nota de corte e sem repetir faixa.
    Empate: a que vem antes no álbum. Ficam de fora as ignoradas e os álbuns
    customizados, que não existem no Spotify.
    """
    track_ids = []
    for review in reviews:
        if review.spotify_album_id.startswith('custom:'):
            continue
        candidates = [
            track for track in review.tracks
            if not track.is_ignored and track.score is not None and track.spotify_track_id
        ]
        if candidates:
            best = min(candidates, key=lambda track: (
                -track.score, track.disc_number is None, track.disc_number or 0, track.track_number
            ))
            track_ids.append(best.spotify_track_id)

    return list(dict.fromkeys(track_ids))

def get_tier_track_ids(user_id, tier: str, period, db_session) -> list:
    """
    As faixas da playlist de um tier: a melhor de cada álbum, do álbum de maior nota para o de menor.
    Vale a review mais recente do álbum no período, como na tierlist. As privadas saem antes dessa
    escolha, como na imagem exportada: a playlist é pública.
    """
    reviews = db_session.query(AlbumReview).filter(
        AlbumReview.user_id == user_id,
        AlbumReview.is_private == False,
        in_brasilia_days(AlbumReview.created_at, period.start, period.end)
    ).options(selectinload(AlbumReview.tracks))\
        .order_by(AlbumReview.created_at.desc(), AlbumReview.id).all()

    latest = {}
    for review in reviews:
        latest.setdefault(review.spotify_album_id, review)

    in_tier = [r for r in latest.values() if r.tier == tier and r.average_score is not None]
    return _best_track_ids(sorted(in_tier, key=lambda r: -r.average_score))

# nota da comunidade: página do álbum e explorar
def community_average():
    """
    Expressão SQL da média de um álbum. É a única conta dela: o álbum tem a mesma nota, e o
    mesmo tier, em todas as telas. Uma casa, como a nota de cada review. Em Numeric, porque a
    soma em ponto flutuante depende da ordem das linhas e mudaria a última casa.
    """
    return func.round(func.avg(cast(AlbumReview.average_score, Numeric)), 1)

# para o explore/bubble
def get_community_bubble(user_id: str, db_session, limit: int = 5):
    """
    Retorna (id do álbum, pessoas) dos álbuns que mais gente avaliou como Tier S
    e que o usuário ainda NÃO avaliou.
    """
    reviewed_ids = db_session.query(AlbumReview.spotify_album_id).filter(
        AlbumReview.user_id == user_id
    )

    # Quem avaliou o mesmo álbum mais de uma vez conta como uma pessoa só
    fans = func.count(AlbumReview.user_id.distinct()).label('fans')

    return db_session.query(AlbumReview.spotify_album_id, fans).filter(
        AlbumReview.tier == 'S',
        AlbumReview.is_private == False,
        AlbumReview.spotify_album_id.not_in(reviewed_ids)
    ).group_by(AlbumReview.spotify_album_id)\
        .order_by(fans.desc(), AlbumReview.spotify_album_id).limit(limit).all()
