import random
from collections import Counter
from typing import List, Optional, Sequence, Union
from app.constants import (
    MONTH_TITLE_ARTIST_PRESETS, MONTH_TITLE_DEFAULTS, MONTH_TITLE_MAX_LENGTH, MONTH_TITLE_PRESETS
)


def generate_monthly_title(
    genres: List[Union[str, List[str]]],
    artists: Sequence[str] = (),
    previous: Optional[str] = None,
    defaults: Sequence[str] = MONTH_TITLE_DEFAULTS[:1],
) -> str:
    """
    Sorteia um título para o mês. Usa o gênero mais ouvido; sem gênero que caiba, o artista mais
    ouvido (um item em `artists` por review); sem nenhum dos dois, um dos títulos de `defaults`.
    Só repete `previous` se não houver nenhuma outra opção.
    """
    for titles in _title_options(genres, artists, defaults):
        others = [title for title in titles if title != previous]
        if others:
            return random.choice(others)

    return previous


def _title_options(genres, artists, defaults):
    """Listas de títulos possíveis, da preferida à última."""
    # Do gênero mais ouvido ao menos ouvido
    for genre, _ in Counter(_clean_genres(genres)).most_common():
        yield _that_fit(preset.format(genre=genre) for preset in MONTH_TITLE_PRESETS)

    # Só os mais ouvidos: com empate, todos eles entram no sorteio
    counts = Counter(name.strip() for name in artists if name and name.strip())
    top = [name for name, count in counts.items() if count == max(counts.values())]
    yield _that_fit(preset.format(artist=name) for name in top for preset in MONTH_TITLE_ARTIST_PRESETS)

    yield list(defaults)


def _that_fit(titles) -> list:
    """Os que cabem inteiros na coluna do título (nunca cortamos palavra no meio)."""
    return [title for title in titles if len(title) <= MONTH_TITLE_MAX_LENGTH]


def _clean_genres(genres) -> list:
    # O banco pode guardar cada item como texto ou como lista de textos
    flat = []
    for item in genres or []:
        flat.extend(item if isinstance(item, list) else [item])
    return [genre.strip().title() for genre in flat if genre and genre.strip()]
