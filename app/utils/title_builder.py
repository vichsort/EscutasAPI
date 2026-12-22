import random
from collections import Counter
from typing import List, Union
from app.constants import MONTH_TITLE_MAX_LENGTH, MONTH_TITLE_PRESETS


def generate_monthly_title(genres: List[Union[str, List[str]]]) -> str:
    """
    Recebe uma lista bruta de gêneros puxada do banco de dados 
    e devolve um título criativo baseado no gênero mais ouvido.
    """
    if not genres:
        return "Mês de Descobertas"  # Fallback elegante caso ele não tenha ouvido nada com gênero

    cleaned_genres = []
    
    for item in genres:
        # Como o banco pode guardar como lista de strings (JSON/Array), precisamos tratar
        if isinstance(item, list):
            cleaned_genres.extend([g.strip().title() for g in item if g])
        elif isinstance(item, str):
            cleaned_genres.append(item.strip().title())

    if not cleaned_genres:
        return "Mês de Descobertas"

    # Do gênero mais ouvido ao menos ouvido, sorteia entre os modelos em que ele
    # cabe inteiro na coluna do título (nunca cortamos palavra no meio)
    for genre, _ in Counter(cleaned_genres).most_common():
        titulos = [modelo.format(genre=genre) for modelo in MONTH_TITLE_PRESETS]
        cabem = [titulo for titulo in titulos if len(titulo) <= MONTH_TITLE_MAX_LENGTH]
        if cabem:
            return random.choice(cabem)

    return "Mês de Descobertas"
