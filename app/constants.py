# Nome do app, que aparece na playlist do Wrapped no Spotify. No front, a marca fica em
# src/constants/brand_constants.js: mude os dois juntos
APP_NAME = "Escutas"

# Regras de Curadoria da Comunidade para classificar ou desclassificar um album.
# Quantos votos líquidos (votos positivos - votos negativos) são necessários 
# para a comunidade alterar o status de um álbum na Platina.
# O texto de AlbumCuration.vue, no front, cita este número.
CURATION_THRESHOLD = 2

# Quantidade de avaliações mínima que precisa ser passada (ou igual) para que ele seja 
# considerado parte do hall da fama representando um album muito valioso em questão
# da sua avaliação.
# O texto de ExploreView.vue, no front, cita este número.
HALL_OF_FAME_MIN_REVIEWS = 2

# Quantidade de dias máximo em que um dia pode ser considerado tendência (está em alta). 
TRENDING_DAYS_LIMIT = 7

# Regras para classificar os tiers, calculada para cada review e armazenada para
# a tier list automática. Se baseia na nota de 0 a 10 e atribui essas classes 
# para cada álbum, que podem ser usadas para criar uma tier list automática. Ela
# pode ser ajustada para refletir as preferências da comunidade, e é uma maneira
# de organizar os álbuns de acordo com a avaliação média, facilitando a visualização
# e comparação entre eles. O critério de desempate é a nota (mais alta fica na frente)
TIER_THRESHOLDS = [
    {"tier": "S", "min_score": 9.5},
    {"tier": "A", "min_score": 8.0},
    {"tier": "B", "min_score": 6.0},
    {"tier": "C", "min_score": 4.0},
    {"tier": "D", "min_score": 2.0},
    {"tier": "E", "min_score": 0.0},
]

def calculate_tier(average_score: float) -> str:
    """
    Dada uma nota média, retorna a qual Tier o álbum pertence.
    """
    for threshold in TIER_THRESHOLDS:
        if average_score >= threshold["min_score"]:
            return threshold["tier"]
            
    return "C"

# Compatibilidade entre duas pessoas, no perfil: a diferença média das notas que já dá 0%, e a
# maior diferença em que um álbum ainda pode aparecer como o que une os dois.
COMPATIBILITY_ZERO_DIFF = 4
COMPATIBILITY_CLOSE_DIFF = 1

# Máximo de rodadas em uma partida de x1
DUEL_MAX_ROUNDS = 10

# Sistema de ranks que são atribuidos automaticamente pra um usuário por ter 
# alcançado um certo número de reviews, platinas, posts, comentários, votos ou 
# streak. Esses ranks são exibidos no perfil do usuário e servem para reconhecer
# e/ou bonificar de certa forma o user. Quando chama na requisição, é passado o JSON completo
USER_RANKS = {
    'REVIEW': {
        'LEVEL_3': {'min': 150, 'title': "Sommelier de Vinil"},
        'LEVEL_2': {'min': 51, 'title': "Crítico"},
        'LEVEL_1': {'min': 11, 'title': "Explorador Musical"},
        'DEFAULT': "Ouvinte Casual"
    },
    'PLATINUM': {
        'LEVEL_3': {'min': 10, 'title': "Arquivista Mestre"},
        'LEVEL_2': {'min': 5, 'title': "Completista"},
        'LEVEL_1': {'min': 1, 'title': "Fã Dedicado"}
    },
    'POST': {
        'LEVEL_3': {'min': 10, 'title': "Biógrafo"},
        'LEVEL_2': {'min': 5, 'title': "Jornalista Musical"},
        'LEVEL_1': {'min': 1, 'title': "Colunista"}
    },
    'COMMENT': {
        'LEVEL_3': {'min': 100, 'title': "Crítico de Plantão"},
        'LEVEL_2': {'min': 20, 'title': "Comentador Ativo"},
        'LEVEL_1': {'min': 5, 'title': "Participante Engajado"}
    },
    'VOTE': {
        'LEVEL_3': {'min': 500, 'title': "Eleitor de Ouro"},
        'LEVEL_2': {'min': 100, 'title': "Eleitor de Prata"},
        'LEVEL_1': {'min': 20, 'title': "Eleitor de Bronze"}
    },
    'STREAK': {
        'LEVEL_3': {'min': 30, 'title': "Maratonista Musical"},
        'LEVEL_2': {'min': 7, 'title': "Viciado em Música"},
        'LEVEL_1': {'min': 3, 'title': "Ouvinte Dedicado"}
    }
}

# Tamanho da coluna users.custom_display_name
DISPLAY_NAME_MAX_LENGTH = 50

# Limites de texto. O da review é o mesmo de REVIEW_TEXT_MAX_LENGTH, no front; o do post conta o HTML
REVIEW_TEXT_MAX_LENGTH = 10_000
POST_CONTENT_MAX_LENGTH = 200_000

# Tamanho da coluna monthly_meta.title
MONTH_TITLE_MAX_LENGTH = 30

# Títulos sorteados para o mês. Os dados do mês só decidem quais grupos podem sair (ver
# utils/title_builder.py). Ao escrever uma frase: até 4 palavras fora o artista, em minúsculas,
# sincera e sem deboche. {artist} não pode pedir "o" ou "a" antes: não sabemos qual seria.
MONTH_TITLES = {
    # Um artista se repetiu no mês
    "artist": [
        "eu e {artist}", "de volta a {artist}", "horas de {artist}",
        "{artist} de novo", "sempre {artist}", "mais {artist}, por favor"
    ],
    # O mês inteiro foi de um artista
    "only_artist": ["{artist} e mais nada", "só deu {artist}", "um mês com {artist}"],
    # Notas altas
    "loved": ["que mês bonito", "ouvi e fiquei", "guardar pra sempre", "mês pra lembrar", "ficou comigo"],
    # Notas baixas
    "let_down": ["não foi dessa vez", "esperava mais", "faltou alguma coisa", "quem sabe depois", "não bateu"],
    "many": ["sem tirar o fone", "um atrás do outro", "mal deu tempo", "só mais um disco", "perdi a conta"],
    "few": ["devagar", "no meu tempo", "um pouco por vez", "sem pressa"],
    "few_and_loved": ["poucos e bons"],
    # Quase nenhum artista repetido
    "varied": ["de tudo um pouco", "sem rumo certo", "por aí", "um de cada", "cada dia uma coisa"],
    # Servem para qualquer mês
    "anytime": [
        "lado b", "volume alto", "fone e café", "ouvindo com calma", "caminho de casa", "tarde de domingo",
        "luz apagada", "janela aberta", "antes de dormir", "de olhos fechados"
    ]
}

# Frases da época do ano, por mês
MONTH_TITLES_BY_MONTH = {
    1: ["começando de novo", "primeiros do ano"],
    2: ["dias de calor", "fim de verão"],
    3: ["águas de março", "fim de verão"],
    4: ["tarde de outono", "folhas no chão"],
    5: ["tarde de outono", "folhas no chão"],
    6: ["disco e cobertor", "dias frios"],
    7: ["disco e cobertor", "dias frios"],
    8: ["agosto sem fim", "fim de inverno"],
    9: ["quase primavera", "fim de inverno"],
    10: ["já é outubro", "tarde de primavera"],
    11: ["o ano voou", "tarde de primavera"],
    12: ["antes do ano acabar", "últimos do ano"]
}

# Limites de cada grupo de MONTH_TITLES
MONTH_TITLE_RULES = {
    "artist_min_reviews": 2,
    "artist_min_share": 0.25,  # parte das reviews do mês que são do artista
    "loved_min_average": 8.5,
    "let_down_max_average": 5.5,
    "many_min_reviews": 15,
    "few_max_reviews": 3,
    "varied_min_reviews": 5,
    "varied_min_share": 0.9  # artistas diferentes / reviews do mês
}

# Palavras chave que são consumidas em utils/text_util.py para classificar ou 
# limpar os títulos dos álbuns e faixas, e que são armazenadas aqui para facilitar a manutenção.
# Se um álbum tem um desses termos no título, ele pode ser classificado como não-canônico 
# (coletânea, ao vivo, edição especial) e uma faixa que contém um desses termos pode ser marcada 
# como ignorável (bônus, take alternativo, versão ao vivo ou remix).
IGNORED_CONTENT_REGEX = {
    "EDITIONS": [
        'deluxe', 'expanded', 'anniversary', 'bonus', 'special edition', 
        'legacy', 'tour edition', 'remaster', 'mix', 'remix', 'mono', 'stereo'
    ],
    "LIVE": [
        'live', 'ao vivo', 'en vivo', 'sessions', 'unplugged', 'concert', 'bbc'
    ],
    "COMPILATIONS": [
        'greatest hits', 'best of', 'anthology', 'essential', 'ultimate', 'platinum collection'
    ],
    "SKIPPABLE_TRACKS": [
        'take', 'demo', 'instrumental', 'acappella', 'backing track', 
        'early version', 'alternate', 'alt version', 'rehearsal'
    ]
}

# Termos que fazem uma faixa vir ignorada numa review nova (ver is_track_skippable)
SKIPPABLE_TRACK_TERMS = list(dict.fromkeys(
    IGNORED_CONTENT_REGEX["SKIPPABLE_TRACKS"] + IGNORED_CONTENT_REGEX["LIVE"] + IGNORED_CONTENT_REGEX["EDITIONS"]
))

# Notas que existem no modo legado: os mesmos valores de LEGACY_OPTIONS, em review_constants.js do front
LEGACY_SCORES = [10.0, 9.9, 9.5, 9.0, 8.5, 7.5, 6.5, 6.0, 4.5, 3.0, 0.0]

# Bem autoexplicativo... São os meses do ano (uau) usado para o wrapped
MESES = {
        1: "Janeiro", 2: "Fevereiro", 3: "Março", 4: "Abril",
        5: "Maio", 6: "Junho", 7: "Julho", 8: "Agosto",
        9: "Setembro", 10: "Outubro", 11: "Novembro", 12: "Dezembro"
    }

# Limite máximo do parâmetro 'limit' no GET /search do Spotify para apps em
# Development Mode (era 50, caiu para 10 em fev/2026).
SPOTIFY_SEARCH_MAX_LIMIT = 10

# Maior Retry-After (em segundos) que vale a pena esperar dentro da própria requisição
# quando o Spotify responde 429. Acima disso (ou com cota estourada) falhamos na hora.
SPOTIFY_MAX_RETRY_AFTER = 10
