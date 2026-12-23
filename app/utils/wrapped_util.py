from html import escape

from app.constants import (
    MESES, WRAPPED_MONTHLY_TEMPLATE, WRAPPED_OPENING_CURRENT, WRAPPED_OPENING_FINISHED, WRAPPED_PLAYLIST_SECTION
)

def generate_monthly_post_content(
    month: int, 
    year: int, 
    stats: dict, 
    best_album_name: str, 
    best_album_artist: str, 
    playlist_url: str | None,
    is_current_month: bool = False
) -> tuple[str, str, str]:
    """
    Retorna uma tupla contendo: (Título, Resumo, Conteúdo em HTML)
    """
    nome_mes = MESES.get(month, "Mês")
    
    # Título e Resumo simples
    title = f"Meu Resumo Musical: {nome_mes} de {year} 🎧"
    total = stats['total_reviews']
    summary = f"Uma viagem por {total} {'álbum' if total == 1 else 'álbuns'}. Descubra qual foi o meu favorito"
    summary += " e ouça a playlist com os melhores do mês!" if playlist_url else "!"

    playlist_section = ""
    if playlist_url:
        playlist_section = WRAPPED_PLAYLIST_SECTION.format(nome_mes=nome_mes, playlist_url=playlist_url)

    # O Preenchimento do Template
    content = WRAPPED_MONTHLY_TEMPLATE.format(
        nome_mes=nome_mes,
        abertura=WRAPPED_OPENING_CURRENT if is_current_month else WRAPPED_OPENING_FINISHED,
        total_albuns='1 álbum' if total == 1 else f'{total} álbuns diferentes',
        average_rating=stats['average_rating'],
        # quote=False: aspas em texto saem iguais da limpeza do blog
        best_album_name=escape(best_album_name, quote=False),
        best_album_artist=escape(best_album_artist, quote=False),
        best_rating=stats['best_review'].average_score,
        playlist_section=playlist_section
    )

    return title, summary, content.strip()