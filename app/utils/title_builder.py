import random
from collections import Counter
from typing import Optional, Sequence
from app.constants import (
    MONTH_TITLE_MAX_LENGTH, MONTH_TITLE_RULES as RULES, MONTH_TITLES, MONTH_TITLES_BY_MONTH
)


def generate_monthly_title(
    month: int,
    artists: Sequence[Optional[str]] = (),
    scores: Sequence[Optional[float]] = (),
    previous: Optional[str] = None,
) -> str:
    """
    Sorteia um título que combine com o mês. `artists` e `scores` (a média do disco) têm um item
    por review. Não repete `previous`.

    Sorteia primeiro o grupo e depois a frase, para uma lista grande não sair mais que as outras.
    """
    groups = []
    for titles in _matching_groups(month, artists, scores):
        # O título nunca é cortado: o que não cabe na coluna fica de fora
        options = [t for t in titles if len(t) <= MONTH_TITLE_MAX_LENGTH and t != previous]
        if options:
            groups.append(options)

    return random.choice(random.choice(groups))


def _matching_groups(month, artists, scores):
    """As listas de frases que fazem sentido para o mês."""
    yield MONTH_TITLES["anytime"]
    yield MONTH_TITLES_BY_MONTH[month]

    total = len(artists)
    if not total:
        return

    counts = Counter(name.strip() for name in artists if name and name.strip())
    yield _artist_titles(counts, total)

    if total >= RULES["varied_min_reviews"] and len(counts) / total >= RULES["varied_min_share"]:
        yield MONTH_TITLES["varied"]

    is_few = total <= RULES["few_max_reviews"]
    if is_few:
        yield MONTH_TITLES["few"]
    elif total >= RULES["many_min_reviews"]:
        yield MONTH_TITLES["many"]

    valid_scores = [score for score in scores if score is not None]
    if not valid_scores:
        return

    average = sum(valid_scores) / len(valid_scores)
    if average >= RULES["loved_min_average"]:
        yield MONTH_TITLES["loved"]
        if is_few and total > 1:
            yield MONTH_TITLES["few_and_loved"]
    elif average <= RULES["let_down_max_average"]:
        yield MONTH_TITLES["let_down"]


def _artist_titles(counts, total) -> list:
    """Frases com o artista que marcou o mês; com empate, todos os empatados entram."""
    most = max(counts.values(), default=0)
    if most < RULES["artist_min_reviews"] or most / total < RULES["artist_min_share"]:
        return []

    templates = MONTH_TITLES["artist"] + (MONTH_TITLES["only_artist"] if most == total else [])
    top = [name for name, count in counts.items() if count == most]
    return [template.format(artist=name) for name in top for template in templates]
